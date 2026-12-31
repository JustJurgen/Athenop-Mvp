"""URL configuration: public website + JSON API + health."""

from apps.accounts.api import MeEndpoint
from apps.website.views import health
from django.contrib import admin
from django.urls import include, path

api_patterns = [
    path("auth/", include("apps.accounts.urls")),
    path("me", MeEndpoint.as_view(), name="me"),
    path("", include("apps.patients.urls")),
    path("", include("apps.documents.urls")),
    path("", include("apps.consent.urls")),
    path("", include("apps.verification.urls")),
    path("", include("apps.audit.urls")),
]

urlpatterns = [
    path("health/", health, name="health"),
    path("admin/", admin.site.urls),
    path("api/config", include("apps.website.urls_api")),
    path("api/", include(api_patterns)),
    path("", include("apps.website.urls")),
]

handler403 = "apps.website.views.error_view"
handler404 = "apps.website.views.error_view"
handler500 = "apps.website.views.error_view"
