"""Sign-in: generic failures, throttling per account and per IP, logout revokes the token."""

from datetime import timedelta

from apps.accounts.models import LoginAttempt
from conftest import PASSWORD
from django.utils import timezone
from knox.models import AuthToken
from rest_framework.test import APIClient


def test_login_returns_token_and_hashes_password(db, patient_user):
    c = APIClient()
    r = c.post("/api/auth/login", {"email": "patient@demo.test", "password": PASSWORD}, format="json")
    assert r.status_code == 200 and len(r.json()["token"]) >= 64
    assert not patient_user.check_password("wrong") and patient_user.check_password(PASSWORD)
    assert patient_user.password.startswith("md5$")  # test settings swap Argon2 for speed; production uses Argon2


def test_failures_are_indistinguishable_and_never_leak_account_existence(db, patient_user):
    c = APIClient()
    bodies = [
        {"email": "patient@demo.test", "password": "wrong"},
        {"email": "nobody@demo.test", "password": "wrong"},
        {"email": "inactive@demo.test", "password": PASSWORD},
    ]
    patient_user.__class__.objects.create_user("inactive@demo.test", PASSWORD, full_name="Inactive", is_active=False)
    answers = [c.post("/api/auth/login", b, format="json") for b in bodies]
    assert {r.status_code for r in answers} == {401}
    assert len({r.json()["message"] for r in answers}) == 1


def test_malformed_login_is_400(db):
    c = APIClient()
    assert c.post("/api/auth/login", {"email": ""}, format="json").status_code == 400
    assert (
        c.post("/api/auth/login", {"email": "a@b.test", "password": "x", "extra": 1}, format="json").status_code == 400
    )


def test_account_is_locked_after_repeated_failures(db, patient_user, settings):
    settings.LOGIN_MAX_FAILURES_PER_ACCOUNT = 3
    c = APIClient()
    for _ in range(3):
        assert (
            c.post("/api/auth/login", {"email": "patient@demo.test", "password": "bad"}, format="json").status_code
            == 401
        )
    r = c.post("/api/auth/login", {"email": "patient@demo.test", "password": PASSWORD}, format="json")
    assert r.status_code == 429
    assert 0 < int(r["Retry-After"]) <= settings.LOGIN_WINDOW_SECONDS
    # The refused request is not a failed attempt of its own.
    assert LoginAttempt.objects.filter(email="patient@demo.test", succeeded=False).count() == 3


def test_retrying_while_locked_does_not_extend_the_lock(db, patient_user, settings):
    """The lock ends one window after the last real failure, however often someone keeps retrying."""
    settings.LOGIN_MAX_FAILURES_PER_ACCOUNT = 3
    c = APIClient()
    wrong = {"email": "patient@demo.test", "password": "bad"}
    right = {"email": "patient@demo.test", "password": PASSWORD}
    for _ in range(3):
        c.post("/api/auth/login", wrong, format="json")
    real_failures = list(LoginAttempt.objects.values_list("id", flat=True))
    for _ in range(5):
        assert c.post("/api/auth/login", wrong, format="json").status_code == 429
        assert c.post("/api/auth/login", right, format="json").status_code == 429
    # Only the three real failures grow old; anything recorded since would still be inside the window.
    LoginAttempt.objects.filter(id__in=real_failures).update(
        at=timezone.now() - timedelta(seconds=settings.LOGIN_WINDOW_SECONDS + 1)
    )
    assert c.post("/api/auth/login", right, format="json").status_code == 200


def test_address_ceiling_refuses_without_counting_as_failure(db, patient_user, settings):
    settings.LOGIN_MAX_FAILURES_PER_IP = 3
    c = APIClient()
    for i in range(3):
        body = {"email": f"nobody-{i}@demo.test", "password": "bad"}
        assert c.post("/api/auth/login", body, format="json").status_code == 401
    r = c.post("/api/auth/login", {"email": "patient@demo.test", "password": PASSWORD}, format="json")
    assert r.status_code == 429 and 0 < int(r["Retry-After"]) <= settings.LOGIN_WINDOW_SECONDS
    assert LoginAttempt.objects.filter(succeeded=False).count() == 3


def test_window_expires_and_login_works_again(db, patient_user, settings):
    settings.LOGIN_MAX_FAILURES_PER_ACCOUNT = 2
    c = APIClient()
    for _ in range(2):
        c.post("/api/auth/login", {"email": "patient@demo.test", "password": "bad"}, format="json")
    LoginAttempt.objects.update(at=timezone.now() - timedelta(seconds=settings.LOGIN_WINDOW_SECONDS + 1))
    assert (
        c.post("/api/auth/login", {"email": "patient@demo.test", "password": PASSWORD}, format="json").status_code
        == 200
    )


def test_logout_deletes_token(db, patient_user):
    c = APIClient()
    token = c.post("/api/auth/login", {"email": "patient@demo.test", "password": PASSWORD}, format="json").json()[
        "token"
    ]
    c.credentials(HTTP_AUTHORIZATION=f"Token {token}")
    assert c.post("/api/auth/logout").status_code == 204
    assert AuthToken.objects.count() == 0
    assert c.get("/api/me").status_code == 401
