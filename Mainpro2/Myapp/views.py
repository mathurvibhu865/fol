from __future__ import annotations
import json
import logging
from django.db.models import Q, Count, Sum, Min

import os
import traceback
from io import StringIO
from datetime import timedelta

from django.conf import settings
from django.core.management import call_command
from django.db import connections, transaction, IntegrityError
from django.db.models import Q, Count, Sum
from django.utils import timezone
from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import viewsets, status, filters, exceptions, generics, permissions
from rest_framework.decorators import action
from rest_framework.parsers import JSONParser, MultiPartParser, FormParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.pagination import PageNumberPagination

from Docpro2.db_router import set_current_tenant , get_current_tenant

from .utils import ensure_alias_for_client
from rest_framework import status
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import JSONParser, MultiPartParser, FormParser
from django.db import transaction
from datetime import datetime
from django.utils import timezone
from django.db.models import Q
from rest_framework import generics, permissions, filters, exceptions
from django_filters.rest_framework import DjangoFilterBackend   
from rest_framework.decorators import action

from .models import FileConfig, Folder, File, FileShare, AuditLog
from .serializers import (
    FileConfigSerializer, FolderSerializer, FileSerializer,
    FileShareSerializer, AuditLogSerializer
)

logger = logging.getLogger("docpro.api")
tax_logger = logging.getLogger("docpro.taxonomy")
bundle_logger = logging.getLogger("docpro.bundle")


# -------------------------------------------------------------------
# Tenant helpers
# -------------------------------------------------------------------
def _get_tenant_from_request(request):
    return getattr(request.user, "tenant", None) or getattr(request, "tenant_info", None)


def _ensure_alias_ready(tenant: dict) -> str:
    if not tenant or "alias" not in tenant:
        raise exceptions.AuthenticationFailed("Tenant alias missing in token.")
    alias = tenant["alias"]

    if alias not in settings.DATABASES:
        if tenant.get("client_username"):
            ensure_alias_for_client(client_username=tenant["client_username"])
        elif tenant.get("client_id"):
            ensure_alias_for_client(client_id=int(tenant["client_id"]))
        elif alias.startswith("client_"):
            ensure_alias_for_client(client_id=int(alias.split("_", 1)[1]))
        else:
            raise exceptions.APIException("Unable to resolve tenant DB.")
    return alias


class RouterTenantContextMixin(APIView):
    """
    Ensure DB router knows the tenant BEFORE any serializer/query runs.
    """
    def initial(self, request, *args, **kwargs):
        alias = _ensure_alias_ready(_get_tenant_from_request(request))
        set_current_tenant(alias)
        return super().initial(request, *args, **kwargs)

    def finalize_response(self, request, response, *args, **kwargs):
        try:
            return super().finalize_response(request, response, *args, **kwargs)
        finally:
            set_current_tenant(None)


class TenantSerializerContextMixin:
    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        alias = _ensure_alias_ready(_get_tenant_from_request(self.request))
        ctx["alias"] = alias
        ctx["request"] = self.request
        return ctx


class _TenantDBMixin:
    def _alias(self) -> str:
        return _ensure_alias_ready(_get_tenant_from_request(self.request))


# -------------------------------------------------------------------
# Register/Prepare DB for a client
# -------------------------------------------------------------------

class RegisterDBByClientAPIView(APIView):
    authentication_classes = []
    permission_classes = []
    parser_classes = [JSONParser]

    def post(self, request):
        client_id = (request.data or {}).get("client_id")
        client_username = (request.data or {}).get("client_username")

        if not client_id and not client_username:
            return Response({"detail": "Provide client_id or client_username."}, status=400)

        try:
            alias = ensure_alias_for_client(
                client_id=int(client_id) if str(client_id).isdigit() else None,
                client_username=client_username if not client_id else None,
            )

            if settings.DEBUG or str(os.getenv("ASSET_AUTO_MIGRATE", "0")) == "1":
                out = StringIO()
                call_command("migrate", "Myapp", database=alias, interactive=False, verbosity=1, stdout=out)
                logger.info("Migrated app 'api' on %s\n%s", alias, out.getvalue())

            try:
                connections[alias].close()
            except Exception:
                pass

            return Response({"detail": "Alias ready", "alias": alias}, status=201)

        except Exception as e:
            logger.exception("RegisterDBByClient failed")
            return Response({"detail": str(e)}, status=400)



# ---------- common helpers ----------

class UserDateFilterMixin:
    """Resolve current user id and apply date range filters."""

    def _current_user_id(self, request):
        override = request.query_params.get("user_id")
        if override and str(override).isdigit():
            return int(override)
        return getattr(getattr(request, "user", None), "id", None)

    def _date_range(self, request):
        """
        Returns (start_dt, end_dt_exclusive), tz-aware.
        Accepts ?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD (inclusive end).
        """
        tz = timezone.get_current_timezone()
        df = request.query_params.get("date_from")
        dt = request.query_params.get("date_to")

        start = None
        end_ex = None

        if df:
            d = parse_date(df)
            if d:
                start = timezone.make_aware(datetime.combine(d, datetime.min.time()), tz)

        if dt:
            d = parse_date(dt)
            if d:
                end_ex = timezone.make_aware(datetime.combine(d + timedelta(days=1), datetime.min.time()), tz)

        return start, end_ex

    def _apply_date_range(self, qs, field_names, start, end_ex):
        """
        OR across the given datetime fields.
        """
        if start:
            cond = Q()
            for f in field_names:
                cond |= Q(**{f + "__gte": start})
            qs = qs.filter(cond)
        if end_ex:
            cond = Q()
            for f in field_names:
                cond |= Q(**{f + "__lt": end_ex})
            qs = qs.filter(cond)
        return qs


# ---------- FileConfig ----------

class FileConfigViewSet(RouterTenantContextMixin, TenantSerializerContextMixin, _TenantDBMixin,
                        viewsets.ModelViewSet):
    serializer_class = FileConfigSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    ordering_fields = ["max_size_mb"]
    ordering = ["-id"]

    def get_queryset(self):
        return FileConfig.objects.using(self._alias()).all()

    def create(self, request, *args, **kwargs):
        alias = self._alias()
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        with transaction.atomic(using=alias):
            obj = FileConfig(**s.validated_data)
            obj.full_clean()
            obj.save(using=alias)
        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"], url_path="current")
    def current(self, request):
        alias = self._alias()
        cfg = FileConfig.objects.using(alias).first()
        if not cfg:
            with transaction.atomic(using=alias):
                cfg = FileConfig.objects.using(alias).create()
        return Response(self.get_serializer(cfg).data)

    @action(detail=False, methods=["post"], url_path="set")
    def set_config(self, request):
        alias = self._alias()
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        with transaction.atomic(using=alias):
            cfg = FileConfig.objects.using(alias).first()
            if cfg:
                for k, v in s.validated_data.items():
                    setattr(cfg, k, v)
                cfg.full_clean()
                cfg.save(using=alias)
            else:
                cfg = FileConfig.objects.using(alias).create(**s.validated_data)
        return Response(self.get_serializer(cfg).data)


# ---------- Folder ----------

class FolderViewSet(RouterTenantContextMixin, TenantSerializerContextMixin, _TenantDBMixin,
                    UserDateFilterMixin, viewsets.ModelViewSet):
    serializer_class = FolderSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["parent", "is_common"]
    search_fields = ["name"]
    ordering_fields = ["name", "is_common"]
    ordering = ["name"]

    def get_queryset(self):
        return Folder.objects.using(self._alias()).all()

    def create(self, request, *args, **kwargs):
        alias = self._alias()
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        with transaction.atomic(using=alias):
            obj = Folder(**s.validated_data)
            obj.full_clean()
            obj.save(using=alias)
            # optional audit
            try:
                AuditLog.objects.using(alias).create(
                    user_id=getattr(request.user, "id", None),
                    folder=obj,
                    action="create",
                )
            except Exception:
                logger.exception("audit write failed for folder create")
        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"], url_path="containing-my-files")
    def containing_my_files(self, request):
        """
        Folders that contain files uploaded by me (?user_id override).
        Date filter on File.uploaded_at.
        """
        alias = self._alias()
        uid = self._current_user_id(request)
        if not uid:
            return Response({"detail": "User not resolved. Pass ?user_id= or authenticate."}, status=400)
        start, end_ex = self._date_range(request)

        file_qs = File.objects.using(alias).filter(uploaded_by_id=uid)
        file_qs = self._apply_date_range(file_qs, ["uploaded_at"], start, end_ex)
        folder_ids = file_qs.values_list("folder_id", flat=True).exclude(folder_id__isnull=True).distinct()

        folders = Folder.objects.using(alias).filter(id__in=folder_ids).order_by("name")
        page = self.paginate_queryset(folders)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(folders, many=True).data)

    @action(detail=False, methods=["get"], url_path="shared-by-me")
    def shared_by_me(self, request):
        """
        Folders with files I shared. Date filter on FileShare.shared_at.
        """
        alias = self._alias()
        uid = self._current_user_id(request)
        if not uid:
            return Response({"detail": "User not resolved. Pass ?user_id= or authenticate."}, status=400)
        start, end_ex = self._date_range(request)

        share_qs = FileShare.objects.using(alias).filter(shared_by_id=uid)
        share_qs = self._apply_date_range(share_qs, ["shared_at"], start, end_ex)
        folder_ids = (
            share_qs.values_list("file__folder_id", flat=True)
                    .exclude(file__folder__isnull=True)
                    .distinct()
        )
        folders = Folder.objects.using(alias).filter(id__in=folder_ids).order_by("name")
        page = self.paginate_queryset(folders)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(folders, many=True).data)

    @action(detail=False, methods=["get"], url_path="shared-to-me-or-common")
    def shared_to_me_or_common(self, request):
        """
        Folders with files shared TO me OR common folders.
        Date filter on FileShare.shared_at (and none for Folder since no timestamp field).
        """
        alias = self._alias()
        uid = self._current_user_id(request)
        if not uid:
            return Response({"detail": "User not resolved. Pass ?user_id= or authenticate."}, status=400)
        start, end_ex = self._date_range(request)

        shares_to_me = FileShare.objects.using(alias).filter(shared_with_id=uid)
        shares_to_me = self._apply_date_range(shares_to_me, ["shared_at"], start, end_ex)
        folder_ids_from_shares = (
            shares_to_me.values_list("file__folder_id", flat=True)
                        .exclude(file__folder__isnull=True)
                        .distinct()
        )

        folders_qs = Folder.objects.using(alias).filter(id__in=folder_ids_from_shares)
        # include common
        folders_qs = folders_qs.union(Folder.objects.using(alias).filter(is_common=True)).order_by("name")

        page = self.paginate_queryset(folders_qs)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(folders_qs, many=True).data)


# ---------- File ----------

class FileViewSet(RouterTenantContextMixin, TenantSerializerContextMixin, _TenantDBMixin,
                  UserDateFilterMixin, viewsets.ModelViewSet):
    serializer_class = FileSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["folder", "uploaded_by_id", "is_common"]
    search_fields = ["name"]
    ordering_fields = ["uploaded_at", "name"]
    ordering = ["-uploaded_at"]

    def get_queryset(self):
        return File.objects.using(self._alias()).select_related("folder").all()

    def create(self, request, *args, **kwargs):
        alias = self._alias()
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)

        validated = dict(s.validated_data)
        uploaded_file = validated.pop("file", None)  # <-- the actual file object

        with transaction.atomic(using=alias):
            obj = File(**validated)
            if uploaded_file:  
                obj.file = uploaded_file
            obj.full_clean()
            obj.save(using=alias)

            try:
                AuditLog.objects.using(alias).create(
                    user_id=getattr(request.user, "id", None),
                    file=obj,
                    action="create",
                )
            except Exception:
                logger.exception("audit write failed for file create")

        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)


    @action(detail=False, methods=["get"], url_path="mine")
    def mine(self, request):
        alias = self._alias()
        uid = self._current_user_id(request)
        if not uid:
            return Response({"detail": "User not resolved. Pass ?user_id= or authenticate."}, status=400)

        start, end_ex = self._date_range(request)
        qs = File.objects.using(alias).filter(uploaded_by_id=uid)
        qs = self._apply_date_range(qs, ["uploaded_at"], start, end_ex).order_by("-uploaded_at", "name")
        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(qs, many=True).data)

    @action(detail=False, methods=["get"], url_path="shared-by-me")
    def shared_by_me(self, request):
        alias = self._alias()
        uid = self._current_user_id(request)
        if not uid:
            return Response({"detail": "User not resolved. Pass ?user_id= or authenticate."}, status=400)

        start, end_ex = self._date_range(request)
        share_qs = FileShare.objects.using(alias).filter(shared_by_id=uid)
        share_qs = self._apply_date_range(share_qs, ["shared_at"], start, end_ex)
        file_ids = share_qs.values_list("file_id", flat=True).distinct()

        files = File.objects.using(alias).filter(id__in=file_ids).order_by("-uploaded_at", "name")
        page = self.paginate_queryset(files)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(files, many=True).data)

    @action(detail=False, methods=["get"], url_path="shared-to-me-or-common")
    def shared_to_me_or_common(self, request):
        alias = self._alias()
        uid = self._current_user_id(request)
        if not uid:
            return Response({"detail": "User not resolved. Pass ?user_id= or authenticate."}, status=400)

        start, end_ex = self._date_range(request)

        shares_to_me = FileShare.objects.using(alias).filter(shared_with_id=uid)
        shares_to_me = self._apply_date_range(shares_to_me, ["shared_at"], start, end_ex)
        file_ids_shared = list(shares_to_me.values_list("file_id", flat=True).distinct())

        common_files_qs = File.objects.using(alias).filter(folder__is_common=True)
        common_files_qs = self._apply_date_range(common_files_qs, ["uploaded_at"], start, end_ex)

        files_qs = File.objects.using(alias).filter(
            Q(id__in=file_ids_shared) | Q(id__in=common_files_qs.values_list("id", flat=True))
        ).order_by("-uploaded_at", "name")

        page = self.paginate_queryset(files_qs)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(files_qs, many=True).data)

    @action(detail=True, methods=["post"], url_path="log-download")
    def log_download(self, request, pk=None):
        alias = self._alias()
        file_obj = self.get_queryset().filter(pk=pk).first()
        if not file_obj:
            return Response({"detail": "File not found."}, status=404)
        try:
            AuditLog.objects.using(alias).create(
                user_id=getattr(request.user, "id", None),
                file=file_obj,
                action="download",
            )
        except Exception:
            logger.exception("audit write failed for download")
        return Response({"detail": "Logged."})


# ---------- FileShare ----------

class FileShareViewSet(RouterTenantContextMixin, TenantSerializerContextMixin, _TenantDBMixin,
                       UserDateFilterMixin, viewsets.ModelViewSet):
    serializer_class = FileShareSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["file", "shared_by_id", "shared_with_id", "can_view", "can_edit", "can_download", "can_delete"]
    ordering_fields = ["shared_at", "shared_by_id", "shared_with_id"]
    ordering = ["-shared_at"]

    def get_queryset(self):
        return FileShare.objects.using(self._alias()).select_related("file").all()

    def create(self, request, *args, **kwargs):
        alias = self._alias()
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = dict(s.validated_data)
        data.setdefault("shared_by_id", getattr(request.user, "id", None))

        with transaction.atomic(using=alias):
            obj = FileShare(**data)
            obj.full_clean()
            obj.save(using=alias)
            try:
                AuditLog.objects.using(alias).create(
                    user_id=getattr(request.user, "id", None),
                    file=obj.file,
                    action="share",
                )
            except Exception:
                logger.exception("audit write failed for share")

        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"], url_path="mine")
    def mine(self, request):
        alias = self._alias()
        uid = self._current_user_id(request)
        if not uid:
            return Response({"detail": "User not resolved. Pass ?user_id= or authenticate."}, status=400)

        start, end_ex = self._date_range(request)
        qs = FileShare.objects.using(alias).filter(shared_by_id=uid)
        qs = self._apply_date_range(qs, ["shared_at"], start, end_ex).order_by("-shared_at")
        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(qs, many=True).data)

    @action(detail=False, methods=["get"], url_path="to-me")
    def to_me(self, request):
        alias = self._alias()
        uid = self._current_user_id(request)
        if not uid:
            return Response({"detail": "User not resolved. Pass ?user_id= or authenticate."}, status=400)

        start, end_ex = self._date_range(request)
        qs = FileShare.objects.using(alias).filter(shared_with_id=uid)
        qs = self._apply_date_range(qs, ["shared_at"], start, end_ex).order_by("-shared_at")
        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(qs, many=True).data)


# ---------- AuditLog (read-only) ----------

class AuditLogViewSet(RouterTenantContextMixin, TenantSerializerContextMixin, _TenantDBMixin,
                      UserDateFilterMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditLogSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["user_id", "file", "folder", "action"]
    ordering_fields = ["timestamp", "user_id", "action"]
    ordering = ["-timestamp"]

    def get_queryset(self):
        return AuditLog.objects.using(self._alias()).select_related("file", "folder").all()

    def list(self, request, *args, **kwargs):
        alias = self._alias()
        start, end_ex = self._date_range(request)
        qs = self.get_queryset()
        qs = self._apply_date_range(qs, ["timestamp"], start, end_ex)
        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(qs, many=True).data)