"""Public website: plain Django templates (ADR-0011). No app screens live here."""

import json
from datetime import timedelta

from apps.audit.services import client_ip_from
from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import connection
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import PilotEnquiryForm
from .funding_data import EHDS_TIMELINE, FUNDING_ROUTES, SCENARIOS
from .models import PilotEnquiry

ENQUIRY_LIMIT_PER_HOUR = 5


def _page(request, template: str, **ctx):
    return render(request, f"website/{template}.html", ctx)


def home(request):
    return _page(request, "home", active="home")


def how_it_works(request):
    return _page(request, "how_it_works", active="how")


def for_clinics(request):
    return _page(request, "for_clinics", active="clinics")


def security(request):
    return _page(request, "security", active="security")


def technology(request):
    return _page(request, "technology", active="technology")


def funding(request):
    return _page(
        request, "funding", active="funding", routes=FUNDING_ROUTES, timeline=EHDS_TIMELINE, scenarios=SCENARIOS
    )


def about(request):
    return _page(request, "about", active="about", form=PilotEnquiryForm())


def demo(request):
    return _page(
        request,
        "demo",
        active="demo",
        app_url=settings.FLET_APP_URL,
        demo_password=settings.DEMO_PASSWORD if settings.DEMO_MODE else "",
        demo_accounts=_demo_accounts(),
    )


def _demo_accounts():
    if not settings.DEMO_MODE:
        return []
    from apps.accounts.models import User

    return list(
        User.objects.filter(email__endswith="@demo.test").order_by("email").values_list("email", flat=True)[:10]
    )


@require_POST
def enquiry(request):
    form = PilotEnquiryForm(request.POST)
    ip = client_ip_from(request)
    recent = (
        PilotEnquiry.objects.filter(client_ip=ip, created_at__gte=timezone.now() - timedelta(hours=1)).count()
        if ip
        else 0
    )
    if recent >= ENQUIRY_LIMIT_PER_HOUR:
        messages.error(request, "Too many messages from this connection. Please try again later.")
        return redirect("website:about")
    if not form.is_valid():
        messages.error(request, "Please check the highlighted fields.")
        return _page(request, "about", active="about", form=form)
    data = {k: v for k, v in form.cleaned_data.items() if k != "website"}
    PilotEnquiry.objects.create(**data, country="BE", client_ip=ip)
    messages.success(request, "Thank you. We will reply within two working days.")
    return redirect("website:about")


# -- machine endpoints -------------------------------------------------------------------


def health(request):
    """Liveness/readiness for the deploy smoke test and the one-command launcher."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        db = "ok"
    except Exception:  # pragma: no cover - only on a broken database
        db = "error"
    body = {
        "status": "ok" if db == "ok" else "degraded",
        "database": db,
        "product": settings.PRODUCT_NAME,
        "version": settings.PRODUCT_VERSION,
        "demo_mode": settings.DEMO_MODE,
    }
    return HttpResponse(json.dumps(body), content_type="application/json", headers={"Cache-Control": "no-store"})


def config(request):
    """GET /api/config - public, no secrets. Tells the app whether demo quick-login exists."""
    body = {
        "product": settings.PRODUCT_NAME,
        "version": settings.PRODUCT_VERSION,
        "demo_mode": settings.DEMO_MODE,
        "demo_accounts": _demo_accounts(),
        "challenge_ttl_seconds": settings.CHALLENGE_TTL_SECONDS,
        "demo_banner": settings.DEMO_BANNER if settings.DEMO_MODE else "",
    }
    return HttpResponse(json.dumps(body), content_type="application/json", headers={"Cache-Control": "no-store"})


@staff_member_required
def enquiries(request):
    """Superuser-only list of pilot enquiries (also in the admin)."""
    items = PilotEnquiry.objects.all()[:200]
    return render(request, "website/enquiries.html", {"items": items, "active": ""})


def error_view(request, exception=None):
    """Friendly, non-revealing error pages. API paths always get the JSON error contract."""
    from django.http import Http404

    if isinstance(exception, Http404):
        status_code = 404  # Http404 carries no status_code attribute
    else:
        status_code = getattr(exception, "status_code", None) or 500
    if request.path.startswith("/api/"):
        code = {403: "FORBIDDEN", 404: "NOT_FOUND", 405: "VALIDATION_ERROR", 429: "TOO_MANY_REQUESTS"}.get(
            status_code, "UNKNOWN"
        )
        return JsonResponse({"error": code, "message": "The request could not be completed."}, status=status_code)
    return render(request, "website/error.html", {"status": status_code, "active": ""}, status=status_code)
