"""URL configuration: public website in four languages + JSON API + health.

English pages live at "/", the other languages under /nl/, /fr/ and /es/ (i18n_patterns
without a prefix for the default language). `{% url %}` follows the page's language.
"""

from apps.accounts.api import MeEndpoint
from apps.website.views import favicon, health, set_language
from django.conf.urls.i18n import i18n_patterns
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
    path("favicon.ico", favicon, name="favicon"),
    path("admin/", admin.site.urls),
    path("api/config", include("apps.website.urls_api")),
    path("api/", include(api_patterns)),
    path("language/<str:code>/", set_language, name="set_language"),
    *i18n_patterns(path("", include("apps.website.urls")), prefix_default_language=False),
]

handler403 = "apps.website.views.error_view"
handler404 = "apps.website.views.error_view"
handler500 = "apps.website.views.error_view"
