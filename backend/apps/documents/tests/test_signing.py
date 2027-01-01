"""Document signatures: every stored document is signed, a forged or changed one is refused, and the
signature can be checked without the server."""

import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest
from apps.audit.chain import verify
from apps.audit.models import AuditEvent
from apps.documents.models import Document, SigningKey
from apps.documents.services import store_document
from apps.documents.signing import receipt_for, sign_document, signature_status, signer_name
from athenop_shared.enums import EventType
from athenop_shared.schemas import VerifyResponse
from conftest import make_document
from django.conf import settings
from rest_framework.test import APIClient

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "verify_document_signature.py"


@pytest.fixture
def c():
    return APIClient()


def _login(c, who):
    from conftest import PASSWORD

    user = getattr(who, "user", who)
    r = c.post("/api/auth/login", {"email": user.email, "password": PASSWORD}, format="json")
    assert r.status_code == 200, r.content
    c.credentials(HTTP_AUTHORIZATION=f"Token {r.json()['token']}")


def _upload(c, title="Vaccination record (fictional)"):
    return c.post(
        "/api/documents",
        {"title": title, "doc_type": "VACCINATION_RECORD", "file": io.BytesIO(b"%PDF-1.4 fictional bytes")},
        format="multipart",
    )


def test_a_stored_document_is_signed_by_the_platform_for_a_patient_upload(c, db, patient):
    _login(c, patient)
    r = _upload(c)
    assert r.status_code == 201, r.content
    assert r.json()["signature_status"] == "valid"
    document = Document.objects.get(title="Vaccination record (fictional)")
    assert signature_status(document) == "valid" and signer_name(document) == "AthenOp"
    assert document.signing_key.organisation_id is None
    private = Path(settings.PRIVATE_STORAGE_ROOT) / "keys" / f"{document.signing_key_id}.bin"
    assert private.exists() and (private.stat().st_mode & 0o777) == 0o600  # private half: a file, owner only


def test_a_clinic_issued_document_is_signed_with_the_clinic_key(c, db, clinician, patient, clinic_a):
    _login(c, clinician)
    r = c.post(
        "/api/documents",
        {
            "title": "Clinic letter (fictional)",
            "doc_type": "OTHER",
            "patient_id": str(patient.pk),
            "file": io.BytesIO(b"%PDF-1.4 clinic bytes"),
        },
        format="multipart",
    )
    assert r.status_code == 201, r.content
    document = Document.objects.get(title="Clinic letter (fictional)")
    assert signer_name(document) == clinic_a.name and document.signing_key.organisation == clinic_a


def test_a_forged_checksum_is_refused_before_anything_is_shown(c, db, clinician, patient, document):
    from apps.consent.tests.test_journey import approved, login, verified_token

    sign_document(document)
    approved(c, clinician, patient, document)
    token = verified_token(c, clinician, patient, document)["token"]

    # someone with storage access replaces the file and "fixes" the recorded checksum: the plain
    # integrity check passes, the signature over the original checksum does not
    document.path.write_bytes(b"%PDF-1.4 replaced bytes")
    Document.objects.filter(pk=document.pk).update(sha256=hashlib.sha256(b"%PDF-1.4 replaced bytes").hexdigest())
    document.refresh_from_db()
    assert document.verify_integrity() and signature_status(document) == "invalid"
    login(c, clinician)
    r = c.post("/api/verify", {"token": token}, format="json")
    assert r.status_code == 200
    body = VerifyResponse.model_validate(r.json())
    assert body.result == "DENIED" and body.reason == "SIGNATURE_INVALID" and body.document is None
    denied = AuditEvent.objects.filter(event_type=EventType.VERIFICATION_DENIED).last()
    assert denied.reason == "SIGNATURE_INVALID"
    # ...and the bytes are not delivered either
    login(c, patient)
    r = c.get(f"/api/documents/{document.pk}/content")
    assert r.status_code == 409 and r.json()["error"] == "DOCUMENT_INTEGRITY_FAILED"
    assert AuditEvent.objects.filter(reason="SIGNATURE_INVALID", event_type=EventType.DOCUMENT_CONTENT_READ).exists()


def test_result_and_headers_carry_the_signature(c, db, clinician, patient, document):
    from apps.consent.tests.test_journey import approved, login, verified_token

    sign_document(document)
    approved(c, clinician, patient, document)
    token = verified_token(c, clinician, patient, document)["token"]
    login(c, clinician)
    body = VerifyResponse.model_validate(c.post("/api/verify", {"token": token}, format="json").json())
    assert body.result == "VERIFIED"
    assert body.signature_status == "valid" and body.signature_algorithm == "Ed25519"
    assert body.signed_by == "Example Clinic (fictional)" and body.signed_at == document.signed_at
    r = c.get(f"/api/documents/{document.pk}/content")
    assert r.status_code == 200
    assert r["X-Content-Signature"] == document.signature and r["X-Content-Signature-Alg"] == "Ed25519"
    assert r["X-Content-Signing-Key"] == document.signing_key.fingerprint


def test_receipt_verifies_offline_and_a_changed_file_is_reported(c, db, patient, document, tmp_path):
    sign_document(document)
    _login(c, patient)
    r = c.get(f"/api/documents/{document.pk}/signature")
    assert r.status_code == 200 and r["Cache-Control"] == "no-store, private"
    receipt = r.json()
    assert receipt["format"] == "athenop-document-signature/1" and receipt["status"] == "valid"
    assert "private" not in json.dumps(receipt).lower()
    receipt_file = tmp_path / "receipt.json"
    receipt_file.write_text(json.dumps(receipt), encoding="utf-8")
    good = tmp_path / "document.pdf"
    good.write_bytes(document.read_bytes())
    run = lambda *paths: subprocess.run(  # noqa: E731
        [sys.executable, str(SCRIPT), *map(str, paths)], capture_output=True, text=True, check=False
    )
    assert run(receipt_file, good).returncode == 0
    bad = tmp_path / "changed.pdf"
    bad.write_bytes(document.read_bytes() + b"x")
    result = run(receipt_file, bad)
    assert result.returncode == 1 and "SHA-256" in result.stdout

    key = c.get(f"/api/signing-keys/{document.signing_key.fingerprint}")
    assert key.status_code == 200 and key.json()["public_key"] == document.signing_key.public_key
    assert "organisation" in key.json()
    assert c.get("/api/signing-keys/does-not-exist").status_code == 404


def test_public_key_endpoint_needs_a_sign_in(c, db, patient, document):
    sign_document(document)
    assert c.get(f"/api/signing-keys/{document.signing_key.fingerprint}").status_code == 401


def test_a_document_from_before_signatures_is_reported_as_unsigned_not_refused(c, db, patient, document):
    _login(c, patient)
    assert c.get(f"/api/documents/{document.pk}").json()["signature_status"] == "unsigned"
    assert signature_status(document) == "unsigned" and receipt_for(document)["status"] == "unsigned"
    r = c.get(f"/api/documents/{document.pk}/content")
    assert r.status_code == 200 and r["X-Content-Signature-Status"] == "unsigned"


def test_signing_twice_keeps_the_first_signature(db, patient, document):
    sign_document(document)
    first = (document.signature, document.signed_at, document.signing_key_id)
    sign_document(document)
    assert (document.signature, document.signed_at, document.signing_key_id) == first


def test_a_lost_private_key_gets_a_new_key_and_keeps_the_old_one(db, patient, document, settings):
    sign_document(document)
    old_key = document.signing_key
    (Path(settings.PRIVATE_STORAGE_ROOT) / "keys" / f"{old_key.id}.bin").unlink()
    other = make_document(patient, document.issuer, title="Second document", organisation=document.issuer_organisation)
    sign_document(other)
    assert other.signing_key != old_key and SigningKey.objects.count() == 2
    assert signature_status(document) == "valid"  # the old public key still verifies the old document


def test_direct_storage_through_the_service_signs_too(db, patient, clinician):
    class Upload:
        def read(self, n):
            self.data = getattr(self, "data", b"%PDF-1.4 service bytes")
            chunk, self.data = self.data[:n], self.data[n:]
            return chunk

        content_type = "application/pdf"

    stored = store_document(
        actor=patient.user,
        patient=patient,
        file=Upload(),
        title="Stored through the service",
        doc_type="OTHER",
        issued_on=None,
    )
    assert signature_status(stored) == "valid"


def test_the_demo_reset_can_run_twice_and_leaves_every_demo_document_signed(db, tmp_path, settings):
    """Signing keys protect their organisation: the reset has to remove them, or a second `./start.sh --reset` fails."""
    from django.core.management import call_command

    settings.PRIVATE_STORAGE_ROOT = tmp_path / "private"
    for _ in range(2):
        call_command("seed_demo", "--reset", "--with-platform_admin" if False else "--with-platform-admin", verbosity=0)
    assert Document.objects.count() >= 3
    assert {signature_status(d) for d in Document.objects.all()} == {"valid"}
    assert SigningKey.objects.count() == Document.objects.values("signing_key").distinct().count()
    assert verify(AuditEvent.objects.order_by("seq")).ok  # a fresh chain starts at 1 after every reset
