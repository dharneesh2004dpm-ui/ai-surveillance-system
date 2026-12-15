from django.contrib import admin
from django.urls import include, path
from apps.incidents.media_views import ProtectedMediaView
from apps.surveillance.views import SystemConfigView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("apps.authentication.urls")),
    path("api/", include("apps.incidents.urls")),
    path("api/", include("apps.surveillance.urls")),
    path("api/config/", SystemConfigView.as_view(), name="system-config"),
    path("api/analytics/", include("apps.analytics.urls")),
    path("api/media/<path:file_path>", ProtectedMediaView.as_view(), name="protected-media"),
]
