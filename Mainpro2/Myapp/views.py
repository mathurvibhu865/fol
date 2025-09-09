# from __future__ import annotations
# import json
# import logging
# from django.db.models import Q, Count, Sum, Min

# import os
# import traceback
# from io import StringIO
# from datetime import timedelta

# from django.conf import settings
# from django.core.management import call_command
# from django.db import connections, transaction, IntegrityError
# from django.db.models import Q, Count, Sum
# from django.utils import timezone
# from django.core.exceptions import ValidationError as DjangoValidationError

# from rest_framework import viewsets, status, filters, exceptions, generics, permissions
# from rest_framework.decorators import action
# from rest_framework.parsers import JSONParser, MultiPartParser, FormParser
# from rest_framework.permissions import IsAuthenticated
# from rest_framework.response import Response
# from rest_framework.views import APIView
# from django_filters.rest_framework import DjangoFilterBackend
# from rest_framework.exceptions import ValidationError as DRFValidationError
# from rest_framework.pagination import PageNumberPagination

# from Docpro2.db_router import set_current_tenant

# from .utils import ensure_alias_for_client

# from rest_framework import status
# from rest_framework.response import Response
# from rest_framework.permissions import IsAuthenticated
# from rest_framework.parsers import JSONParser, MultiPartParser, FormParser
# from django.db import transaction
# from datetime import datetime
# from django.utils import timezone
# from django.db.models import Q
# from rest_framework import generics, permissions, filters, exceptions
# from django_filters.rest_framework import DjangoFilterBackend
# from rest_framework.decorators import action


# logger = logging.getLogger("asset.api")
# tax_logger = logging.getLogger("asset.taxonomy")
# bundle_logger = logging.getLogger("asset.bundle")



# def _get_tenant_from_request(request):
#     return getattr(request.user, "tenant", None) or getattr(request, "tenant_info", None)


# def _ensure_alias_ready(tenant: dict) -> str:
#     if not tenant or "alias" not in tenant:
#         raise exceptions.AuthenticationFailed("Tenant alias missing in token.")
#     alias = tenant["alias"]

#     if alias not in settings.DATABASES:
#         if tenant.get("client_username"):
#             ensure_alias_for_client(client_username=tenant["client_username"])
#         elif tenant.get("client_id"):
#             ensure_alias_for_client(client_id=int(tenant["client_id"]))
#         elif alias.startswith("client_"):
#             ensure_alias_for_client(client_id=int(alias.split("_", 1)[1]))
#         else:
#             raise exceptions.APIException("Unable to resolve tenant DB.")
#     return alias


# class RouterTenantContextMixin(APIView):
#     """
#     Ensure DB router knows the tenant BEFORE any serializer/query runs.
#     """
#     def initial(self, request, *args, **kwargs):
#         alias = _ensure_alias_ready(_get_tenant_from_request(request))
#         set_current_tenant(alias)
#         return super().initial(request, *args, **kwargs)

#     def finalize_response(self, request, response, *args, **kwargs):
#         try:
#             return super().finalize_response(request, response, *args, **kwargs)
#         finally:
#             set_current_tenant(None)


# class TenantSerializerContextMixin:
#     def get_serializer_context(self):
#         ctx = super().get_serializer_context()
#         alias = _ensure_alias_ready(_get_tenant_from_request(self.request))
#         ctx["alias"] = alias
#         ctx["request"] = self.request
#         return ctx


# class _TenantDBMixin:
#     def _alias(self) -> str:
#         return _ensure_alias_ready(_get_tenant_from_request(self.request))



# class RegisterDBByClientAPIView(APIView):
#     authentication_classes = []
#     permission_classes = []
#     parser_classes = [JSONParser]

#     def post(self, request):
#         client_id = (request.data or {}).get("client_id")
#         client_username = (request.data or {}).get("client_username")

#         if not client_id and not client_username:
#             return Response({"detail": "Provide client_id or client_username."}, status=400)

#         try:
#             alias = ensure_alias_for_client(
#                 client_id=int(client_id) if str(client_id).isdigit() else None,
#                 client_username=client_username if not client_id else None,
#             )

#             if settings.DEBUG or str(os.getenv("ASSET_AUTO_MIGRATE", "0")) == "1":
#                 out = StringIO()
#                 call_command("migrate", "Myapp", database=alias, interactive=False, verbosity=1, stdout=out)
#                 logger.info("Migrated app 'api' on %s\n%s", alias, out.getvalue())

#             try:
#                 connections[alias].close()
#             except Exception:
#                 pass

#             return Response({"detail": "Alias ready", "alias": alias}, status=201)

#         except Exception as e:
#             logger.exception("RegisterDBByClient failed")
#             return Response({"detail": str(e)}, status=400)
        
        
from django.shortcuts import render
import json
import logging
from django.db.models import Q, Count, Sum, Min
import Myapp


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

#from Myapp.db_router import set_current_tenant

from Docpro2.db_router import set_current_tenant, get_current_tenant




from Myapp.utils import ensure_alias_for_client
from rest_framework import status
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import JSONParser, MultiPartParser, FormParser
from django.db import transaction
from datetime import datetime
from django.utils import timezone
from django.db.models import Q
from rest_framework import generics, permissions, filters, exceptions

from rest_framework.decorators import action


from Myapp.models import Folder, PersonalFile, File, CommonFile, SharedFile
from Myapp.serializers import (
    FolderSerializer, PersonalFileSerializer,
    FileSerializer, CommonFileSerializer, SharedFileSerializer
)


logger = logging.getLogger("asset.api")
tax_logger = logging.getLogger("asset.taxonomy")
bundle_logger = logging.getLogger("asset.bundle")

class RegisterDBByClientAPIView(APIView):
    def post(self, request):
        client_name = request.data.get("client_name")

        # set tenant for current request
        set_current_tenant(client_name)

        return Response({
            "message": f"Tenant set to {get_current_tenant()}"
        })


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
                logger.info("Migrated app 'Myapp' on %s\n%s", alias, out.getvalue())

            try:
                connections[alias].close()
            except Exception:
                pass

            return Response({"detail": "Alias ready", "alias": alias}, status=201)

        except Exception as e:
            logger.exception("RegisterDBByClient failed")
            return Response({"detail": str(e)}, status=400)
        

from Myapp.serializers import (
    FolderSerializer,
    PersonalFileSerializer,
    FileSerializer,
    CommonFileSerializer,
    SharedFileSerializer
)

from Myapp.models import Folder, PersonalFile, File, CommonFile, SharedFile

class FolderViewSet(RouterTenantContextMixin, TenantSerializerContextMixin, _TenantDBMixin, viewsets.ModelViewSet):
    serializer_class = FolderSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["id", "name"]
    search_fields = ["name", "description"]
    ordering_fields = ["id", "name", "created_at"]
    ordering = ["-id"]
    
    def get_queryset(self):
        alias = self._alias()
        if not alias:
            return DRFValidationError("Tenant alias missing in token.")
        return Folder.objects.using(alias).all()
    
    def perform_create(self, serializer):
        alias = self._alias()
        try:
            with transaction.atomic(using=alias):
                serializer.save()
        except DjangoValidationError as e:
            raise DRFValidationError(e.message_dict)
        except IntegrityError as e:
            raise DRFValidationError(str(e))
        
    def perform_update(self, serializer):
        alias = self._alias()
        try:
            with transaction.atomic(using=alias):
                serializer.save()
        except DjangoValidationError as e:
            raise DRFValidationError(e.message_dict)
        except IntegrityError as e:
            raise DRFValidationError(str(e))
        except Exception as e:
            logger.exception("FolderViewSet perform_update failed")
            raise DRFValidationError(str(e))
    
    def perform_destroy(self, instance):
        alias = self._alias()
        try:
            with transaction.atomic(using=alias):
                instance.delete()
        except Exception as e:
            logger.exception("FolderViewSet perform_destroy failed")
            raise DRFValidationError(str(e))
        



class PersonalFileViewSet(RouterTenantContextMixin, TenantSerializerContextMixin, _TenantDBMixin, viewsets.ModelViewSet):
    serializer_class = PersonalFileSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["id", "name", "uploaded_by_me", "uploaded_for_me"]
    search_fields = ["name", "uploaded_by__username", "uploaded_for__username"]
    ordering_fields = ["id", "name", "uploaded_at"]
    ordering = ["-id"]
    
    def get_queryset(self):
        alias = self._alias()
        if not alias:
            return DRFValidationError("Tenant alias missing in token.")
        return PersonalFile.objects.using(alias).all()
    
    def perform_create(self, serializer):
        alias = self._alias()
        try:
            with transaction.atomic(using=alias):
                serializer.save()
        except DjangoValidationError as e:
            raise DRFValidationError(e.message_dict)
        except IntegrityError as e:
            raise DRFValidationError(str(e))
        
    def perform_update(self, serializer):
        alias = self._alias()
        try:
            with transaction.atomic(using=alias):
                serializer.save()
        except DjangoValidationError as e:
            raise DRFValidationError(e.message_dict)
        except IntegrityError as e:
            raise DRFValidationError(str(e))
        except Exception as e:
            logger.exception("PersonalFileViewSet perform_update failed")
            raise DRFValidationError(str(e))
    
    def perform_destroy(self, instance):
        alias = self._alias()
        try:
            with transaction.atomic(using=alias):
                instance.delete()
        except Exception as e:
            logger.exception("PersonalFileViewSet perform_destroy failed")
            raise DRFValidationError(str(e))
        
class FileViewSet(RouterTenantContextMixin, TenantSerializerContextMixin, _TenantDBMixin, viewsets.ModelViewSet):
    serializer_class=FileSerializer
    permission_classes=[IsAuthenticated]
    parser_classes=[JSONParser, MultiPartParser, FormParser]
    filter_backends=[DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields=["id", "filename", "is_common", "uploaded_by_me", "uploaded_for_me", "folder"]
    #search_fields=["filename", "uploaded_by__username", "uploaded_for"]
    ordering_fields=["id", "filename", "created_at"]
    ordering=["-id"]
    
    def get_queryset(self):
        alias=self._alias()
        if not alias:
            return DRFValidationError("Tenant alias missing in token.")
        return File.objects.using(alias).all()
    
    
    def perform_create(self, serializer):
        alias=self._alias()
        try:
            with transaction.atomic(using=alias):
                serializer.save()
        except DjangoValidationError as e:
            raise DRFValidationError(e.message_dict)
        except IntegrityError as e:
            raise DRFValidationError(str(e))
        except Exception as e:
            logger.exception("FileViewSet perform_create failed")
            raise DRFValidationError(str(e))
        
    def perform_update(self, serializer):
        alias=self._alias()
        try:
            with transaction.atomic(using=alias):
                serializer.save()
        except DjangoValidationError as e:
            raise DRFValidationError(e.message_dict)
        except IntegrityError as e:
            raise DRFValidationError(str(e))
        except Exception as e:
            logger.exception("FileViewSet perform_update failed")
            raise DRFValidationError(str(e))
    def perform_destroy(self, instance):
        alias=self._alias()
        try:
            with transaction.atomic(using=alias):
                instance.delete()
        except Exception as e:
            logger.exception("FileViewSet perform_destroy failed")
            raise DRFValidationError(str(e))

                            
class CommonFileViewSet(RouterTenantContextMixin, TenantSerializerContextMixin, _TenantDBMixin, viewsets.ModelViewSet):
    serializer_class=CommonFileSerializer
    permission_classes=[IsAuthenticated]
    parser_classes=[JSONParser, MultiPartParser, FormParser]
    filter_backends=[DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields=["id", "name", "uploaded_by"]
    search_fields=["name", "uploaded_by__username"]
    ordering_fields=["id", "name", "uploaded_at"]
    ordering=["-id"]
    
    def get_queryset(self):
        alias=self._alias()
        if not alias:
            return DRFValidationError("Tenant alias missing in token.")
        return CommonFile.objects.using(alias).all()
    
    def perform_create(self, serializer):
        alias=self._alias()
        try:
            with transaction.atomic(using=alias):
                serializer.save()
        except DjangoValidationError as e:
            raise DRFValidationError(e.message_dict)
        except IntegrityError as e:
            raise DRFValidationError(str(e))
        except Exception as e:
            logger.exception("CommonFileViewSet perform_create failed")
            raise DRFValidationError(str(e))
        
    def perform_update(self, serializer):
        alias=self._alias()
        try:
            with transaction.atomic(using=alias):
                serializer.save()
        except DjangoValidationError as e:
            raise DRFValidationError(e.message_dict)
        except IntegrityError as e:
            raise DRFValidationError(str(e))
        except Exception as e:
            logger.exception("CommonFileViewSet perform_update failed")
            raise DRFValidationError(str(e))
    
    def perform_destroy(self, instance):
        alias=self._alias()
        try:
            with transaction.atomic(using=alias):
                instance.delete()
        except Exception as e:
            logger.exception("CommonFileViewSet perform_destroy failed")
            raise DRFValidationError(str(e))
        
class SharedFileViewSet(RouterTenantContextMixin, TenantSerializerContextMixin, _TenantDBMixin, viewsets.ModelViewSet):
    serializer_class=SharedFileSerializer
    permission_classes=[IsAuthenticated]
    parser_classes=[JSONParser, MultiPartParser, FormParser]
    filter_backends=[DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields=["id", "file", "shared_with_user_id"]
    search_fields=["file__filename", "shared_with_user_id"]
    ordering_fields=["id", "shared_at"]
    ordering=["-id"]
    
    def get_queryset(self):
        alias=self._alias()
        if not alias:
            return DRFValidationError("Tenant alias missing in token.")
        return SharedFile.objects.using(alias).all()
    
    def perform_create(self, serializer):
        alias=self._alias()
        try:
            with transaction.atomic(using=alias):
                serializer.save()
        except DjangoValidationError as e:
            raise DRFValidationError(e.message_dict)
        except IntegrityError as e:
            raise DRFValidationError(str(e))
        except Exception as e:
            logger.exception("SharedFileViewSet perform_create failed")
            raise DRFValidationError(str(e))
        
    def perform_update(self, serializer):
        alias=self._alias()
        try:
            with transaction.atomic(using=alias):
                serializer.save()
        except DjangoValidationError as e:
            raise DRFValidationError(e.message_dict)
        except IntegrityError as e:
            raise DRFValidationError(str(e))
        except Exception as e:
            logger.exception("SharedFileViewSet perform_update failed")
            raise DRFValidationError(str(e))
    
    def perform_destroy(self, instance):
        alias=self._alias()
        try:
            with transaction.atomic(using=alias):
                instance.delete()
        except Exception as e:
            logger.exception("SharedFileViewSet perform_destroy failed")
            raise DRFValidationError(str(e))
        
        
        
        
        
        
# Create your views here.



















































        
        
        
        
        
        