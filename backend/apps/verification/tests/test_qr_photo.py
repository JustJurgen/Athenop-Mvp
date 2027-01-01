"""Scan a photo of the QR code: the token comes out of the picture, nothing is stored, only clinic staff."""

import io

import pytest
import segno
from apps.audit.models import AuditEvent
from apps.verification.qr import decode_qr_from_image
from conftest import PASSWORD
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient


@pytest.fixture
def c():
    return APIClient()


def _login(c, who):
    user = getattr(who, "user", who)
    r = c.post("/api/auth/login", {"email": user.email, "password": PASSWORD}, format="json")
    assert r.status_code == 200, r.content
    c.credentials(HTTP_AUTHORIZATION=f"Token {r.json()['token']}")


def _photo(token: str, rotate: float = 0, scale: int = 8) -> bytes:
    buf = io.BytesIO()
    segno.make(token, error="m").save(buf, kind="png", scale=scale, border=3)
    buf.seek(0)
    image = Image.open(buf).convert("RGB")
    if rotate:
        image = image.rotate(rotate, expand=True, fillcolor="white")
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=85)
    return out.getvalue()


def test_the_token_is_read_from_a_photo_even_when_the_picture_is_tilted():
    token = "k" + "A1b2C3d4E5f6G7h8" * 3
    assert decode_qr_from_image(_photo(token, rotate=7)) == [token]


def test_a_picture_without_a_code_gives_nothing_and_rubbish_is_refused():
    blank = io.BytesIO()
    Image.new("RGB", (300, 300), "white").save(blank, format="PNG")
    assert decode_qr_from_image(blank.getvalue()) == []
    with pytest.raises(ValueError):
        decode_qr_from_image(b"this is not an image at all")


def test_clinician_decodes_a_photo_and_nothing_is_stored_or_disclosed(c, db, clinician, patient, settings):
    from pathlib import Path

    token = "k" + "z" * 40
    _login(c, clinician)
    before = AuditEvent.objects.count()  # the sign-in itself is audited; decoding a photo is not an event
    files_before = {p for p in Path(settings.PRIVATE_STORAGE_ROOT).rglob("*") if p.is_file()}
    photo = SimpleUploadedFile("photo.jpg", _photo(token), "image/jpeg")
    r = c.post("/api/verification-challenges/decode", {"file": photo}, format="multipart")
    assert r.status_code == 200 and r.json() == {"found": True, "token": token, "count": 1}
    assert AuditEvent.objects.count() == before  # nothing happened that needs an audit event
    assert {p for p in Path(settings.PRIVATE_STORAGE_ROOT).rglob("*") if p.is_file()} == files_before
    r = c.post("/api/verification-challenges/decode", {"file": io.BytesIO(b"")}, format="multipart")
    assert r.status_code == 400 and r.json()["error"] == "VALIDATION_ERROR"
    r = c.post(
        "/api/verification-challenges/decode",
        {"file": SimpleUploadedFile("photo.jpg", b"not an image", "image/jpeg")},
        format="multipart",
    )
    assert r.status_code == 400 and r.json()["error"] == "VALIDATION_ERROR"


def test_only_clinic_staff_can_decode(c, db, patient, clinician):
    _login(c, patient)
    assert c.post("/api/verification-challenges/decode", {"file": _photo("kx")}, format="multipart").status_code == 403
    c.credentials()
    assert c.post("/api/verification-challenges/decode", {"file": _photo("kx")}, format="multipart").status_code == 401
