from django.conf import settings


def site(request):
    return {
        "SITE": {
            "name": settings.PRODUCT_NAME,
            "tagline": settings.PRODUCT_TAGLINE,
            "version": settings.PRODUCT_VERSION,
            "demo_mode": settings.DEMO_MODE,
            "demo_banner": settings.DEMO_BANNER,
            "flet_app_url": settings.FLET_APP_URL,
        }
    }
