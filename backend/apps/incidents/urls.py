from django.urls import include, path
from rest_framework.routers import DefaultRouter
from apps.incidents.views import IncidentAlertViewSet

router = DefaultRouter()
router.register("alerts", IncidentAlertViewSet, basename="alert")

urlpatterns = [
    path("", include(router.urls)),
]
