from urllib.parse import quote

from apps.website import branding
from apps.website.funding_data import TESTS_PASSED
from apps.website.middleware import language_without_prefix
from apps.website.translations import DEFAULT, LANGUAGE_CODES, LANGUAGE_NAMES, translate
from django.conf import settings
from django.urls import reverse
from django.utils import timezone


def site(request):
    """Everything every page needs: brand files, the language switch and the demo address."""
    language = getattr(request, "LANGUAGE_CODE", DEFAULT)
    plain_path = language_without_prefix(request.path)
    query = request.META.get("QUERY_STRING", "")
    same_page = plain_path + (f"?{query}" if query else "")
    languages = [
        {
            "code": code,
            "name": LANGUAGE_NAMES[code],
            "flag": branding.flag_url(code),
            "url": f"{reverse('set_language', args=[code])}?next={quote(same_page)}",
            "href": ("" if code == DEFAULT else f"/{code}") + plain_path,
            "active": code == language,
        }
        for code in LANGUAGE_CODES
    ]
    app_url = settings.FLET_APP_URL + ("&" if "?" in settings.FLET_APP_URL else "?") + f"lang={language}"
    return {
        "SITE": {
            "name": settings.PRODUCT_NAME,
            "tagline": translate(language, "site.tagline"),
            "version": settings.PRODUCT_VERSION,
            "demo_mode": settings.DEMO_MODE,
            "demo_password": settings.DEMO_PASSWORD if settings.DEMO_MODE else "",
            "lang": language,
            "languages": languages,
            "active_flag": next(item["flag"] for item in languages if item["active"]),
            "logo": branding.logo_url(),
            "mark": branding.mark_url(),
            "app_url": app_url,
            "tests": TESTS_PASSED,
            "year": timezone.localdate().year,
        }
    }
