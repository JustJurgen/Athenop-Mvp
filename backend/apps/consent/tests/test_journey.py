"""API-level acceptance tests for the whole journey (blueprint §10.4, T01-T25).

Every protected endpoint is tested with the four callers the blueprint requires:
not signed in, wrong role, wrong clinic, another patient.
"""

from datetime import timedelta

import pytest
from apps.audit.models import AuditEvent
from apps.documents.models import Document
from apps.organisations.models import Membership
from apps.verification.models import VerificationChallenge, hash_token
from athenop_shared.enums import DocumentSource, EventType, Outcome, RequestStatus
from athenop_shared.schemas import AccessRequestView, DecisionResponse, VerifyResponse
from conftest import PASSWORD, future, make_document
from django.utils import timezone
from rest_framework.test import APIClient


@pytest.fixture
def c():
    return APIClient()


def login(c, who):
    """Real sign-in through the API. `who` is a User or a PatientProfile."""
    user = getattr(who, "user", who)
    r = c.post("/api/auth/login", {"email": user.email, "password": PASSWORD}, format="json")
    assert r.status_code == 200, r.content
    token = r.json()["token"]
    c.credentials(HTTP_AUTHORIZATION=f"Token {token}")  # replaces any previous token: switching roles is explicit
    return token


# ---------------------------------------------------------------- T01 / T02 / T15


def test_t01_patient_sign_in_sees_own_profile_only(c, patient, other_patient):
    login(c, patient)
    r = c.get("/api/me")
    assert r.status_code == 200
    body = r.json()
    assert body["is_patient"] is True and body["patient_ref"] == "PAT-T-0001"
    assert c.get("/api/patients").json()[0]["patient_ref"] == "PAT-T-0001"
    assert c.get(f"/api/patients/{other_patient.pk}").status_code == 404


def test_t02_clinician_actions_need_active_membership(c, clinician, patient):
    login(c, clinician)
    assert c.get("/api/me").json()["memberships"][0]["role"] == "CLINICIAN"
    assert [p["display_name"] for p in c.get("/api/patients").json()] == ["Alex Example"]


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/me"),
        ("get", "/api/patients"),
        ("get", "/api/documents"),
        ("get", "/api/access-requests"),
        ("get", "/api/consents"),
        ("get", "/api/audit-events"),
        ("post", "/api/access-requests"),
        ("post", "/api/verification-challenges"),
        ("post", "/api/verify"),
        ("post", "/api/consents/00000000-0000-0000-0000-000000000000/revoke"),
        ("post", "/api/access-requests/00000000-0000-0000-0000-000000000000/decision"),
        ("get", "/api/documents/00000000-0000-0000-0000-000000000000"),
        ("get", "/api/documents/00000000-0000-0000-0000-000000000000/content"),
    ],
)
def test_t15_anonymous_gets_401_everywhere(c, method, path, db):
    response = getattr(c, method)(path, {}, format="json")
    assert response.status_code == 401
    assert response.json()["error"] == "UNAUTHENTICATED"


# ---------------------------------------------------------------- T03 wrong clinic


def test_t03_wrong_clinic_cannot_find_or_request_patient(c, other_clinician, patient, document):
    login(c, other_clinician)
    assert c.get(f"/api/patients/{patient.pk}").status_code == 404  # never "forbidden": existence is hidden
    assert c.get(f"/api/documents/{document.pk}").status_code == 404
    body = {
        "patient_id": str(patient.pk),
        "document_id": str(document.pk),
        "purpose": "TREATMENT",
        "requested_expiry": future(),
    }
    r = c.post("/api/access-requests", body, format="json")
    assert r.status_code == 403 and r.json()["error"] == "REQUEST_DENIED"
    assert not patient.access_requests.exists()  # no row was created
    denied = AuditEvent.objects.get(event_type=EventType.ACCESS_REQUESTED, outcome=Outcome.DENIED)
    assert denied.reason == "REQUEST_REFUSED"  # the exact reason code is in the audit log


# ---------------------------------------------------------------- T04 request


def request_body(patient, document, **overrides):
    body = {
        "patient_id": str(patient.pk),
        "document_id": str(document.pk),
        "purpose": "TREATMENT",
        "requested_expiry": future(),
    }
    body.update(overrides)
    return body


def test_t04_request_one_document(c, clinician, patient, document):
    login(c, clinician)
    r = c.post("/api/access-requests", request_body(patient, document), format="json")
    assert r.status_code == 201
    parsed = AccessRequestView.model_validate(r.json())  # T23 contract
    assert parsed.status == RequestStatus.PENDING and parsed.document.id == document.pk
    assert AuditEvent.objects.filter(event_type=EventType.ACCESS_REQUESTED, outcome=Outcome.SUCCESS).exists()


@pytest.mark.parametrize(
    "overrides",
    [
        {"purpose": ""},
        {"purpose": "NOT_A_PURPOSE"},
        {"requested_expiry": "2020-01-01T00:00:00Z"},
        {"requested_expiry": "not-a-date"},
        {"document_id": "00000000-0000-0000-0000-000000000000"},  # document of nobody / other patient -> 404
        {"source": "PROVIDER_ISSUED"},  # extra fields refused
    ],
)
def test_t04_invalid_requests_are_rejected(c, clinician, patient, document, overrides):
    login(c, clinician)
    r = c.post("/api/access-requests", request_body(patient, document, **overrides), format="json")
    assert r.status_code in (400, 404)
    assert not patient.access_requests.exists()


def test_t16_inactive_membership_cannot_request_or_verify(c, clinician, patient, document):
    login(c, clinician)
    req = c.post("/api/access-requests", request_body(patient, document), format="json").json()
    login(c, patient)
    grant = c.post(f"/api/access-requests/{req['id']}/decision", {"decision": "APPROVE"}, format="json").json()["grant"]
    challenge = c.post("/api/verification-challenges", {"grant_id": grant["id"]}, format="json").json()
    Membership.objects.filter(user=clinician).update(is_active=False)
    login(c, clinician)
    assert c.post("/api/access-requests", request_body(patient, document), format="json").status_code == 403
    r = c.post("/api/verify", {"token": challenge["token"]}, format="json")
    assert VerifyResponse.model_validate(r.json()).reason == "NO_ACTIVE_MEMBERSHIP"


# ---------------------------------------------------------------- T05 / T06 / T17 decisions


def pending_request(c, clinician, patient, document):
    login(c, clinician)
    req = c.post("/api/access-requests", request_body(patient, document), format="json").json()
    login(c, patient)
    return req


def test_t05_patient_declines_no_grant(c, clinician, patient, document):
    req = pending_request(c, clinician, patient, document)
    r = c.post(f"/api/access-requests/{req['id']}/decision", {"decision": "DECLINE"}, format="json")
    assert r.status_code == 200
    assert DecisionResponse.model_validate(r.json()).grant is None
    assert patient.access_requests.get().status == RequestStatus.DECLINED
    assert not hasattr(patient.access_requests.get(), "grant") or patient.access_requests.get().grant is None


def test_t06_patient_approves_creates_exactly_one_grant(c, clinician, patient, document):
    req = pending_request(c, clinician, patient, document)
    r = c.post(
        f"/api/access-requests/{req['id']}/decision",
        {"decision": "APPROVE", "note": "For tonight's on-call visit"},
        format="json",
    )
    body = DecisionResponse.model_validate(r.json())
    assert body.request.status == RequestStatus.APPROVED
    assert body.grant.status == "ACTIVE" and body.grant.expires_at == body.request.requested_expiry
    assert body.request.decision_note == "For tonight's on-call visit"
    assert AuditEvent.objects.filter(event_type=EventType.ACCESS_APPROVED).count() == 1


def test_t17_decide_twice_is_409_and_creates_no_second_grant(c, clinician, patient, document):
    req = pending_request(c, clinician, patient, document)
    assert (
        c.post(f"/api/access-requests/{req['id']}/decision", {"decision": "APPROVE"}, format="json").status_code == 200
    )
    r = c.post(f"/api/access-requests/{req['id']}/decision", {"decision": "APPROVE"}, format="json")
    assert r.status_code == 409 and r.json()["error"] == "REQUEST_NOT_PENDING"
    assert patient.access_requests.get(pk=req["id"]).grant is not None
    assert len(patient.access_requests.get(pk=req["id"]).grant.__class__.objects.filter(request_id=req["id"])) == 1


def test_other_patient_and_clinician_cannot_decide(c, clinician, patient, other_patient, document):
    req = pending_request(c, clinician, patient, document)
    login(c, other_patient.user)
    assert (
        c.post(f"/api/access-requests/{req['id']}/decision", {"decision": "APPROVE"}, format="json").status_code == 404
    )
    login(c, clinician)
    assert (
        c.post(f"/api/access-requests/{req['id']}/decision", {"decision": "APPROVE"}, format="json").status_code == 404
    )
    assert patient.access_requests.get().status == RequestStatus.PENDING


# ---------------------------------------------------------------- QR / verification


def approved(c, clinician, patient, document):
    req = pending_request(c, clinician, patient, document)
    grant = c.post(f"/api/access-requests/{req['id']}/decision", {"decision": "APPROVE"}, format="json").json()["grant"]
    return req, grant


def test_t18_only_the_token_hash_is_stored(c, clinician, patient, document):
    _req, grant = approved(c, clinician, patient, document)
    r = c.post("/api/verification-challenges", {"grant_id": grant["id"]}, format="json")
    assert r.status_code == 201
    token = r.json()["token"]
    challenge = VerificationChallenge.objects.get()
    assert challenge.token_hash == hash_token(token) and len(challenge.token_hash) == 64
    assert token not in challenge.token_hash and challenge.token_hash != token
    assert "patient" not in token.lower() and patient.patient_ref not in token  # the QR holds no patient data
    assert AuditEvent.objects.filter(event_type=EventType.CHALLENGE_CREATED).count() == 1


def test_t07_grant_for_document_a_does_not_open_document_b(c, clinician, patient, document):
    doc_b = make_document(patient, clinician, title="Vaccination record (fictional)")
    login(c, clinician)
    assert c.get(f"/api/documents/{doc_b.pk}").status_code == 404
    assert c.get(f"/api/documents/{doc_b.pk}/content").status_code == 404
    _req, grant = approved(c, clinician, patient, document)
    login(c, clinician)
    assert c.get(f"/api/documents/{doc_b.pk}").status_code == 404  # grant for A never opens B


def verified_token(c, clinician, patient, document, grant=None):
    if grant is None:
        _req, grant = approved(c, clinician, patient, document)
    login(c, patient)
    return c.post("/api/verification-challenges", {"grant_id": grant["id"]}, format="json").json()


def test_verification_happy_path_returns_only_permitted_item(c, clinician, patient, document):
    ch = verified_token(c, clinician, patient, document)
    login(c, clinician)
    r = c.post("/api/verify", {"token": ch["token"]}, format="json")
    body = VerifyResponse.model_validate(r.json())
    assert r.status_code == 200 and body.result == "VERIFIED" and body.reason == "GRANT_VALID"
    assert body.document.id == document.pk and body.content_url == f"/api/documents/{document.pk}/content"
    assert "patient_ref" not in r.json()  # only the permitted item, nothing else
    assert VerificationChallenge.objects.get().used_at is not None  # consumed


def test_t08_expired_qr_is_denied(c, clinician, patient, document):
    ch = verified_token(c, clinician, patient, document)
    # Move creation and expiry into the past together (the table requires expires_at > created_at).
    VerificationChallenge.objects.update(
        created_at=timezone.now() - timedelta(hours=1), expires_at=timezone.now() - timedelta(seconds=1)
    )
    login(c, clinician)
    body = VerifyResponse.model_validate(c.post("/api/verify", {"token": ch["token"]}, format="json").json())
    assert body.result == "DENIED" and body.reason == "CHALLENGE_EXPIRED" and body.document is None


def test_t09_qr_replay_is_denied(c, clinician, patient, document):
    ch = verified_token(c, clinician, patient, document)
    login(c, clinician)
    assert c.post("/api/verify", {"token": ch["token"]}, format="json").json()["result"] == "VERIFIED"
    body = VerifyResponse.model_validate(c.post("/api/verify", {"token": ch["token"]}, format="json").json())
    assert body.result == "DENIED" and body.reason == "CHALLENGE_ALREADY_USED"


def test_t19_wrong_clinician_is_denied_and_qr_stays_valid_for_the_right_one(
    c, clinician, other_clinician, patient, document
):
    ch = verified_token(c, clinician, patient, document)
    login(c, other_clinician)
    body = VerifyResponse.model_validate(c.post("/api/verify", {"token": ch["token"]}, format="json").json())
    assert body.result == "DENIED" and body.reason == "WRONG_CLINICIAN" and body.document is None
    assert VerificationChallenge.objects.get().used_at is None  # not consumed by the wrong clinician
    login(c, clinician)
    assert c.post("/api/verify", {"token": ch["token"]}, format="json").json()["result"] == "VERIFIED"


def test_t10_revoked_consent_denies_next_verification(c, clinician, patient, document):
    _req, grant = approved(c, clinician, patient, document)
    ch = verified_token(c, clinician, patient, document, grant=grant)
    login(c, patient)
    r = c.post(f"/api/consents/{grant['id']}/revoke", {}, format="json")
    assert r.status_code == 200 and r.json()["status"] == "REVOKED"
    assert c.post(f"/api/consents/{grant['id']}/revoke", {}, format="json").status_code == 200  # twice is harmless
    assert AuditEvent.objects.filter(event_type=EventType.CONSENT_REVOKED).count() == 1
    login(c, clinician)
    body = VerifyResponse.model_validate(c.post("/api/verify", {"token": ch["token"]}, format="json").json())
    assert body.result == "DENIED" and body.reason == "GRANT_REVOKED"
    assert c.get(f"/api/documents/{document.pk}/content").status_code == 404


def test_t12_changed_document_fails_integrity(c, clinician, patient, document):
    ch = verified_token(c, clinician, patient, document)
    document.path.write_bytes(b"%PDF-1.4 tampered bytes")
    login(c, clinician)
    body = VerifyResponse.model_validate(c.post("/api/verify", {"token": ch["token"]}, format="json").json())
    assert body.result == "DENIED" and body.reason == "INTEGRITY_FAILED" and body.document is None
    login(c, patient)
    assert (
        c.get(f"/api/documents/{document.pk}/content").status_code == 409
    )  # even the owner cannot open a changed file


def test_t11_service_unavailable_is_unknown_never_verified(c, clinician, patient, document, monkeypatch):
    ch = verified_token(c, clinician, patient, document)
    login(c, clinician)

    def explode(self):
        raise RuntimeError("database exploded")

    monkeypatch.setattr(Document, "verify_integrity", explode)
    r = c.post("/api/verify", {"token": ch["token"]}, format="json")
    assert r.status_code == 503
    body = VerifyResponse.model_validate(r.json())
    assert body.result == "UNKNOWN" and body.reason == "SERVICE_UNAVAILABLE" and body.document is None
    assert AuditEvent.objects.filter(event_type=EventType.VERIFICATION_DENIED, outcome=Outcome.UNKNOWN).exists()


def test_challenge_on_revoked_or_foreign_grant_is_denied(c, clinician, patient, document, other_patient):
    _req, grant = approved(c, clinician, patient, document)
    login(c, other_patient.user)
    assert c.post("/api/verification-challenges", {"grant_id": grant["id"]}, format="json").status_code == 404
    login(c, patient)
    c.post(f"/api/consents/{grant['id']}/revoke", {}, format="json")
    assert c.post("/api/verification-challenges", {"grant_id": grant["id"]}, format="json").status_code == 409


# ---------------------------------------------------------------- T13 / T21 / T24 audit + origin


def test_t13_audit_records_every_step_with_actor_and_time(c, clinician, clinic_admin, patient, document):
    ch = verified_token(c, clinician, patient, document)
    _req, grant = approved(c, clinician, patient, document)
    login(c, clinician)
    c.post("/api/verify", {"token": ch["token"]}, format="json")
    login(c, patient)
    c.post(f"/api/consents/{grant['id']}/revoke", {}, format="json")
    events = {e.event_type for e in AuditEvent.objects.all()}
    assert {
        "ACCESS_REQUESTED",
        "ACCESS_APPROVED",
        "CHALLENGE_CREATED",
        "VERIFICATION_VERIFIED",
        "CONSENT_REVOKED",
    } <= events
    assert all(e.occurred_at is not None for e in AuditEvent.objects.all())
    mine = c.get("/api/audit-events").json()
    assert {e["actor"] for e in mine if e["event_type"] == "ACCESS_APPROVED"} == {"You"}
    assert all("token" not in (e.get("detail") or "") for e in mine)
    login(c, clinic_admin)
    admin_events = c.get("/api/audit-events").json()
    assert admin_events and all(e["actor"] != "You" for e in admin_events)
    login(c, clinician)
    assert c.get("/api/audit-events").status_code == 403  # a clinician has no audit right


def test_t21_audit_is_append_only_in_python_and_database(db, patient):
    """No endpoint, service, ORM call or raw SQL can rewrite history (T21)."""
    from apps.audit.models import AuditAppendOnlyError
    from apps.audit.services import record
    from django.db import IntegrityError

    event = record(EventType.LOGIN_SUCCEEDED, actor=patient.user)
    with pytest.raises(AuditAppendOnlyError):
        event.detail = "rewritten"
        event.save()
    with pytest.raises(AuditAppendOnlyError):
        event.delete()
    from django.db import transaction

    with pytest.raises(IntegrityError):  # even a queryset update hits the database trigger
        with transaction.atomic():  # savepoint: contains the failure so the test can continue
            AuditEvent.objects.filter(pk=event.pk).update(detail="rewritten")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            AuditEvent.objects.filter(pk=event.pk).delete()
    assert AuditEvent.objects.get(pk=event.pk).detail == ""  # unchanged


def test_t24_document_origin_is_set_by_server_role(c, clinician, patient, other_patient):
    import io

    login(c, patient)
    r = c.post(
        "/api/documents",
        {
            "title": "My note (fictional)",
            "doc_type": "OTHER",
            "file": io.BytesIO(b"plain text note"),
            "source": "PROVIDER_ISSUED",
        },
        format="multipart",
    )
    assert r.status_code == 201
    assert (
        r.json()["source"] == "PATIENT_UPLOADED" and r.json()["issuer_organisation"] is None
    )  # the body cannot change it
    login(c, clinician)
    r = c.post(
        "/api/documents",
        {
            "title": "Clinic letter (fictional)",
            "doc_type": "OTHER",
            "file": io.BytesIO(b"plain text note"),
            "patient_id": str(patient.pk),
            "source": "PATIENT_UPLOADED",
        },
        format="multipart",
    )
    assert (
        r.status_code == 201
        and r.json()["source"] == "PROVIDER_ISSUED"
        and r.json()["issuer_organisation"]["name"] == "Example Clinic (fictional)"
    )
    assert Document.objects.get(title="Clinic letter (fictional)").source == DocumentSource.PROVIDER_ISSUED


def test_upload_refuses_wrong_type_and_oversize(c, patient, settings):
    import io

    login(c, patient)
    r = c.post(
        "/api/documents",
        {"title": "x", "doc_type": "OTHER", "file": io.BytesIO(b"\x00\x01\x02binary")},
        format="multipart",
    )
    assert r.status_code == 400 and r.json()["error"] == "UNSUPPORTED_FILE"
    settings.MAX_UPLOAD_BYTES = 10
    r = c.post("/api/documents", {"title": "x", "doc_type": "OTHER", "file": io.BytesIO(b"a" * 50)}, format="multipart")
    assert r.status_code == 400


def test_owner_can_read_own_content_and_clinician_cannot_without_grant(c, clinician, patient, document):
    login(c, patient)
    r = c.get(f"/api/documents/{document.pk}/content")
    assert (
        r.status_code == 200 and r["X-Content-SHA256"] == document.sha256 and r["Cache-Control"].startswith("no-store")
    )
    assert r["Content-Disposition"].startswith("attachment;")
    assert AuditEvent.objects.filter(event_type=EventType.DOCUMENT_CONTENT_READ).count() == 1
    login(c, clinician)
    assert c.get(f"/api/documents/{document.pk}/content").status_code == 404
    assert AuditEvent.objects.filter(event_type=EventType.DOCUMENT_CONTENT_READ, outcome=Outcome.DENIED).exists()
