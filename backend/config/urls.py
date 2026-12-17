"""Project URL configuration."""

from django.contrib import admin
from django.urls import include, path

from config.views import health_check


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health_check, name="health-check"),
    path("api/auth/", include("accounts.urls")),
    path("api/push/", include("push.urls")),
    path("api/admin/triggers/", include("triggers.urls")),
    path("api/admin/templates/", include("notifications.urls")),
]
