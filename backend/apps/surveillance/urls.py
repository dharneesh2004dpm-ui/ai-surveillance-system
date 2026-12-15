from django.urls import include, path
from rest_framework.routers import DefaultRouter
from apps.surveillance.views import CameraViewSet, ProtectedAssetViewSet, RestrictedZoneViewSet

router = DefaultRouter()
router.register("cameras", CameraViewSet, basename="camera")
router.register("zones", RestrictedZoneViewSet, basename="zone")
router.register("assets", ProtectedAssetViewSet, basename="asset")

urlpatterns = [
    path("", include(router.urls)),
]
