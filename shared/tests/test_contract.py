"""T23: the Pydantic schemas (backend) and the dataclasses (app) describe the same JSON."""

from datetime import datetime, timezone

from athenop_shared import models as m
from athenop_shared import schemas as s

NOW = datetime(2026, 12, 18, 9, 30, tzinfo=timezone.utc)
DOC_ID = "7c1e9a40-22b4-4c8e-8e51-6a0d3f2b7c10"


def document_json():
    return s.DocumentView(
        id=DOC_ID,
        title="Medication list (fictional)",
        doc_type="MEDICATION_LIST",
        source="PROVIDER_ISSUED",
        sha256="a" * 64,
        size_bytes=1234,
        issued_on="2026-11-03",
        issuer={"id": "5e0c0f1a-1111-4f0a-8a1a-000000000001", "name": "Dr. Sam Example"},
        issuer_organisation={"id": "91aa0000-2222-4f0a-8a1a-000000000002", "name": "Example Clinic (fictional)"},
        created_at=NOW,
    ).model_dump(mode="json")


def request_json():
    return s.AccessRequestView(
        id="a1d94c07-7e2b-4f0a-b8a3-5d61c2e9f340",
        status="PENDING",
        purpose="TREATMENT",
        requested_expiry=NOW,
        created_at=NOW,
        decided_at=None,
        patient={
            "id": "0b6f2c1e-5a1d-4f7e-9d2a-3c1f7a8b9e01",
            "patient_ref": "PAT-DEMO-0001",
            "display_name": "Alex Example",
        },
        document=document_json(),
        requester={"id": "5e0c0f1a-1111-4f0a-8a1a-000000000001", "name": "Dr. Sam Example"},
        organisation={"id": "91aa0000-2222-4f0a-8a1a-000000000002", "name": "Example Clinic (fictional)"},
    ).model_dump(mode="json")


def test_document_view_parses_on_both_sides():
    s.DocumentView.model_validate(document_json())
    d = m.DocumentView.from_dict(document_json())
    assert d.title == "Medication list (fictional)" and d.source_label == "Clinician / clinic issued"


def test_access_request_view_parses_on_both_sides():
    s.AccessRequestView.model_validate(request_json())
    r = m.AccessRequestView.from_dict(request_json())
    assert r.status == "PENDING" and r.requester.name == "Dr. Sam Example" and r.requested_expiry.year == 2026


def test_grant_and_decision_parse_on_both_sides():
    grant_json = s.ConsentGrantView(
        id="c3b7e5d2-1f0a-4b9c-a6d8-2e4f6a8c0b12",
        status="ACTIVE",
        starts_at=NOW,
        expires_at=NOW,
        revoked_at=None,
        request=request_json(),
    ).model_dump(mode="json")
    body = s.DecisionResponse(request=request_json(), grant=grant_json).model_dump(mode="json")
    s.DecisionResponse.model_validate(body)
    parsed = m.DecisionResponse.from_dict(body)
    assert parsed.grant is not None and parsed.request.id == body["request"]["id"]


def test_verify_response_parse_on_both_sides():
    body = s.VerifyResponse(
        result="VERIFIED",
        reason="GRANT_VALID",
        document=document_json(),
        content_url=f"/api/documents/{DOC_ID}/content",
        grant_expires_at=NOW,
        checked_at=NOW,
    ).model_dump(mode="json")
    s.VerifyResponse.model_validate(body)
    v = m.VerifyResponse.from_dict(body)
    assert v.verified is True
    denied = s.VerifyResponse(result="DENIED", reason="CHALLENGE_ALREADY_USED", checked_at=NOW).model_dump(mode="json")
    assert m.VerifyResponse.from_dict(denied).verified is False
    unknown = m.VerifyResponse.from_dict({"result": "UNKNOWN", "reason": "SERVICE_UNAVAILABLE"})
    assert unknown.verified is False and unknown.document is None


def test_audit_event_parse_on_both_sides():
    body = s.AuditEventView(
        id="d90e1b3a-3333-4f0a-8a1a-000000000003",
        occurred_at=NOW,
        event_type="ACCESS_REQUESTED",
        outcome="SUCCESS",
        actor="Dr. Sam Example (Example Clinic)",
        target="Medication list (fictional)",
        reason=None,
    ).model_dump(mode="json")
    s.AuditEventView.model_validate(body)
    assert m.AuditEventView.from_dict(body).actor.startswith("Dr. Sam")


def test_extra_fields_are_refused_on_the_wire():
    import pydantic
    import pytest

    with pytest.raises(pydantic.ValidationError):
        s.CreateAccessRequest.model_validate(
            {
                "patient_id": "0b6f2c1e-5a1d-4f7e-9d2a-3c1f7a8b9e01",
                "document_id": DOC_ID,
                "purpose": "TREATMENT",
                "requested_expiry": NOW.isoformat(),
                "source": "PROVIDER_ISSUED",
            }
        )


def test_every_reason_has_a_plain_message():
    from athenop_shared.enums import ERROR_MESSAGES, REASON_MESSAGES, ErrorCode, ReasonCode

    assert set(REASON_MESSAGES) == set(ReasonCode)
    assert set(ERROR_MESSAGES) >= set(ErrorCode) - {ErrorCode.DOCUMENT_INTEGRITY_FAILED, ErrorCode.UNSUPPORTED_FILE}
