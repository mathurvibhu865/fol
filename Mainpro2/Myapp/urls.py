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


from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import FolderViewSet
from .views import RegisterDBByClientAPIView, FolderViewSet,PersonalFileViewSet

router = DefaultRouter()
router.register(r'folders', FolderViewSet, basename='folder'),
router.register(r'personal-files', PersonalFileViewSet, basename='personalfile')
router.register(r'files', PersonalFileViewSet, basename='file')
router.register(r'common-files', PersonalFileViewSet, basename='commonfile')
router.register(r'shared-files', PersonalFileViewSet, basename='SharedFile')



urlpatterns = [
    path('register/', RegisterDBByClientAPIView.as_view(), name='register_db_by_client'),
    path('', include(router.urls)),   # ✅ all folder routes
    #path('api/', include('Myapp.urls')),
]

