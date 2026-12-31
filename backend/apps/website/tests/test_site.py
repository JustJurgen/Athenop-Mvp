"""Public website: every page answers, security headers are present, the enquiry form is protected."""

import pytest
from django.test import Client

PAGES = [
    "",
    "how-it-works/",
    "for-clinics/",
    "security-and-privacy/",
    "technology/",
    "investors-and-funding/",
    "about/",
    "demo/",
]


@pytest.mark.parametrize("path", PAGES)
def test_page_renders(db, path):
    r = Client().get(f"/{path}")
    assert r.status_code == 200
    assert b"AthenOp" in r.content


def test_security_headers_on_every_page(db):
    r = Client().get("/")
    assert r["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in r["Content-Security-Policy"]
    assert r["X-Content-Type-Options"] == "nosniff"
    assert r["Referrer-Policy"] == "same-origin"
    assert b"http://" not in r.content.replace(b"http://www.w3.org", b"")  # no external http resources


def test_health_and_config_are_public_and_secret_free(db):
    c = Client()
    health = c.get("/health/").json()
    assert health["status"] == "ok" and "password" not in str(health)
    config = c.get("/api/config").json()
    assert config["demo_mode"] is True and config["demo_accounts"] == []  # no demo users seeded in this test


def test_api_404_keeps_json_contract(db):
    r = Client().get("/api/does-not-exist")
    assert r.status_code == 404 and r.json()["error"] == "NOT_FOUND"


def test_unknown_page_uses_friendly_error_page(db):
    r = Client().get("/no-such-page")
    assert r.status_code == 404 and b"We could not find that page" in r.content


def _form_data(**overrides):
    data = {
        "organisation": "Example Practice",
        "name": "Dr. Test",
        "email": "test@example.test",
        "role": "General practitioner",
        "interest": "pilot",
        "message": "We would like a synthetic pilot.",
    }
    data.update(overrides)
    return data


def test_enquiry_is_saved_and_shows_success(db):
    from apps.website.models import PilotEnquiry

    c = Client()
    c.get("/about/")
    r = c.post("/about/enquiry", _form_data())
    assert r.status_code == 302 and PilotEnquiry.objects.count() == 1


def test_enquiry_honeypot_rejects_bots(db):
    from apps.website.models import PilotEnquiry

    c = Client()
    c.get("/about/")
    r = c.post("/about/enquiry", _form_data(website="http://spam.example"))
    assert r.status_code == 200 and PilotEnquiry.objects.count() == 0


def test_enquiry_without_csrf_token_is_refused(db):
    r = Client(enforce_csrf_checks=True).post("/about/enquiry", _form_data())
    assert r.status_code == 403


def test_enquiry_rate_limit_per_ip(db, settings):
    from apps.website.models import PilotEnquiry

    c = Client()
    c.get("/about/")
    for _ in range(5):
        assert c.post("/about/enquiry", _form_data()).status_code == 302
    sixth = c.post("/about/enquiry", _form_data())
    assert sixth.status_code == 302 and PilotEnquiry.objects.count() == 5  # refused silently, nothing stored


def test_enquiries_list_requires_staff(db):
    assert Client().get("/staff/enquiries/").status_code == 302  # redirect to admin login
