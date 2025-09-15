# from django.contrib import admin
# from django.urls import path, include
# from .views import FolderViewSet
# from rest_framework.routers import DefaultRouter

# router = DefaultRouter()
# router.register(r'folders', FolderViewSet, basename='folder')

# urlpatterns = [
#     path('admin/', admin.site.urls),
#     path('api/', include(router.urls)),
# ]


# from django.urls import path, include
# from rest_framework.routers import DefaultRouter









    



# docpro/urls.py  (app-level)
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from .views import RegisterDBByClientAPIView




from .views import (
    FileConfigViewSet,
    FolderViewSet,
    FileViewSet,
    FileShareViewSet,
    AuditLogViewSet,
)

app_name = "docpro"

router = DefaultRouter()


router.register(r'file-config', FileConfigViewSet, basename='file-config')
router.register(r'folders', FolderViewSet, basename='folders')
router.register(r'files', FileViewSet, basename='files')
router.register(r'shares', FileShareViewSet, basename='shares')
router.register(r'audit-logs', AuditLogViewSet, basename='audit-logs')

urlpatterns = [
    path('', include(router.urls)),
    path('register-db/', RegisterDBByClientAPIView.as_view(), name='register_db_by_client'),
    path('api/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    

]

