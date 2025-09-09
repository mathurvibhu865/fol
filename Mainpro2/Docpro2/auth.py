# Docpro2/auth.py
"""
Custom DRF authentication for inter-service JWTs with tenant bootstrap.

Requirements / Setup
--------------------
1) In settings.py set ONE shared secret across issuer & verifier:
   SHARED_JWT_SECRET=<same value in both services>

   # minimal:
   import os
   JWT_SIGNING_KEY = os.getenv("SHARED_JWT_SECRET", "dev-change-me")
   SIMPLE_JWT = {
       "ALGORITHM": "HS256",
       "SIGNING_KEY": JWT_SIGNING_KEY,  # if this service also issues tokens
   }

2) In settings.py ensure DRF uses this authenticator:
   REST_FRAMEWORK = {
       "DEFAULT_AUTHENTICATION_CLASSES": [
           "Docpro2.auth.ExternalJWTAuthentication",
       ],
       "DEFAULT_PERMISSION_CLASSES": [
           "rest_framework.permissions.IsAuthenticated",
       ],
   }

3) Token must include:
   - username  (or tenant.username)
   - tenant_alias (e.g., "client_24")
   Optional: client_username / client_id for DB alias bootstrap
"""

from __future__ import annotations

from typing import Optional, Tuple, Dict, Any
import logging

import jwt
from django.conf import settings
from rest_framework.authentication import BaseAuthentication
from rest_framework import exceptions

# Your helper that ensures DB alias exists/connected for a client
from Myapp.utils import ensure_alias_for_client

logger = logging.getLogger(__name__)


# ---------- Lightweight user object for DRF ----------
class SimpleJWTUser:
    """
    A minimal user-like object for DRF that always authenticates as True.
    Attach permissions/tenant info from the token payload.
    """
    def __init__(self, user_id: Any, username: str, permissions: Dict[str, Any] | None, tenant: Dict[str, Any] | None = None):
        self.id = user_id
        self.username = username
        self.permissions = permissions or {}
        self.tenant = tenant or {}

    @property
    def is_authenticated(self) -> bool:  # DRF checks this
        return True

    @property
    def is_anonymous(self) -> bool:
        return False

    def __str__(self) -> str:
        return f"{self.__class__.__name__}({self.username})"

    # Optional: integrate with Django permission checks if you later need them
    def has_perm(self, perm: str, obj=None) -> bool:
        # naive: allow if explicit flag true or a wildcard is set
        return bool(self.permissions.get(perm) or self.permissions.get("*"))

    def has_perms(self, perm_list) -> bool:
        return all(self.has_perm(p) for p in perm_list)

    def has_module_perms(self, app_label) -> bool:
        return True


# ---------- Helpers ----------
def _get_setting(name: str, default=None):
    return getattr(settings, name, default)


def _get_simple_jwt_setting(key: str, default=None):
    sj = getattr(settings, "SIMPLE_JWT", {}) or {}
    return sj.get(key, default)


def _select_key_for_alg(alg: str) -> str:
    """
    Choose the verification key based on the token's algorithm.
    HS*  -> shared secret
    RS*  -> public verifying key
    """
    if alg.upper().startswith("RS"):
        key = _get_setting("JWT_VERIFYING_KEY") or _get_simple_jwt_setting("VERIFYING_KEY")
        if not key:
            raise exceptions.AuthenticationFailed("Server misconfigured: missing VERIFYING_KEY for RS tokens.")
        return key

    # Default HS*
    key = (
        _get_setting("JWT_SIGNING_KEY")
        or _get_simple_jwt_setting("SIGNING_KEY")
        or _get_setting("SECRET_KEY")
    )
    if not key:
        raise exceptions.AuthenticationFailed("Server misconfigured: missing signing key.")
    return key


def _extract_claim(payload: dict, key: str, nested_root: str = "tenant"):
    """
    Try top-level claim, else nested: payload[nested_root][key]
    """
    if key in payload:
        return payload.get(key)
    nested = payload.get(nested_root) or {}
    return nested.get(key)


# ---------- Main authenticator ----------
class ExternalJWTAuthentication(BaseAuthentication):
    """
    Reads 'Authorization: Bearer <jwt>' and validates against shared secret / verifying key.
    On success, sets request.tenant_info and returns (SimpleJWTUser, token).
    """
    accepted_algs = tuple(_get_setting("JWT_ACCEPTED_ALGS", ("HS256", "RS256")))

    def authenticate(self, request) -> Optional[Tuple[SimpleJWTUser, str]]:
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return None

        token = auth_header.split(" ", 1)[1].strip()
        if token.count(".") != 2:
            raise exceptions.AuthenticationFailed("Malformed JWT (expected 3 segments).")

        # Read header w/o verifying signature
        try:
            header = jwt.get_unverified_header(token)
        except jwt.InvalidTokenError:
            raise exceptions.AuthenticationFailed("Malformed JWT header.")

        alg = (header.get("alg") or "HS256").upper()
        if alg not in self.accepted_algs:
            raise exceptions.AuthenticationFailed(f"Unsupported JWT alg '{alg}'.")

        key = _select_key_for_alg(alg)

        # Optional verification settings
        audience = _get_setting("JWT_AUDIENCE")
        issuer = _get_setting("JWT_ISSUER")
        verify_aud = bool(_get_setting("JWT_VERIFY_AUDIENCE", False))
        leeway = int(_get_setting("JWT_LEEWAY", 10))

        # Decode / verify signature & claims
        try:
            payload = jwt.decode(
                token,
                key=key,
                algorithms=[alg],
                audience=audience if verify_aud else None,
                issuer=issuer,
                options={"verify_aud": verify_aud},
                leeway=leeway,
            )
        except jwt.ExpiredSignatureError:
            raise exceptions.AuthenticationFailed("Token expired.")
        except jwt.InvalidAudienceError:
            raise exceptions.AuthenticationFailed("Invalid audience.")
        except jwt.InvalidIssuerError:
            raise exceptions.AuthenticationFailed("Invalid issuer.")
        except jwt.InvalidSignatureError:
            raise exceptions.AuthenticationFailed("Invalid signature.")
        except jwt.DecodeError:
            raise exceptions.AuthenticationFailed("Malformed token.")
        except jwt.InvalidTokenError as e:
            if _get_setting("DEBUG", False):
                raise exceptions.AuthenticationFailed(f"Invalid token: {e}")
            raise exceptions.AuthenticationFailed("Invalid token.")

        # ----- Extract required claims -----
        tenant_alias = _extract_claim(payload, "tenant_alias")
        username = _extract_claim(payload, "username")
        if not tenant_alias:
            raise exceptions.AuthenticationFailed("Tenant alias missing in token.")
        if not username:
            raise exceptions.AuthenticationFailed("Username missing in token.")

        client_username = _extract_claim(payload, "client_username")
        client_id = _extract_claim(payload, "client_id")
        user_id = payload.get("user_id")
        permissions = payload.get("permissions", {}) or {}

        # ----- Ensure tenant DB alias exists -----
        try:
            if client_username:
                ensure_alias_for_client(client_username=client_username)
            elif client_id:
                ensure_alias_for_client(client_id=int(client_id))
            elif str(tenant_alias).startswith("client_"):
                # allow alias format "client_<id>"
                ensure_alias_for_client(client_id=int(str(tenant_alias).split("_", 1)[1]))
            else:
                raise RuntimeError("No client identifier present to register tenant DB.")
        except Exception as e:
            logger.exception("Tenant DB setup failed")
            raise exceptions.AuthenticationFailed(f"Tenant DB setup failed: {e}")

        # ----- Build user & attach request context -----
        tenant_info = {
            "alias": tenant_alias,
            "client_username": client_username,
            "client_id": client_id,
            "user_id": user_id,
            "username": username,
        }

        user = SimpleJWTUser(
            user_id=user_id,
            username=username,
            permissions=permissions,
            tenant=tenant_info,
        )

        # Make tenant info available to views/serializers
        setattr(request, "tenant_info", tenant_info)

        return user, token