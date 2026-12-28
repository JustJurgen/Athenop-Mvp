import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db


def test_health():
    client = APIClient()
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_login_returns_token():
    User = get_user_model()
    User.objects.create_user(
        username="clinician",
        email="clinician@example.com",
        password="StrongPass123!",
    )
    client = APIClient()
    response = client.post(
        "/api/auth/login",
        {"email": "clinician@example.com", "password": "StrongPass123!"},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["token"]


def test_login_wrong_password():
    User = get_user_model()
    User.objects.create_user(
        username="clinician",
        email="clinician@example.com",
        password="StrongPass123!",
    )
    client = APIClient()
    response = client.post(
        "/api/auth/login",
        {"email": "clinician@example.com", "password": "wrong"},
        format="json",
    )
    assert response.status_code == 401


def test_me_requires_auth():
    client = APIClient()
    response = client.get("/api/me")
    assert response.status_code == 401
