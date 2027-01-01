"""The hash chain over the audit log: every event links to the previous one, tampering is detected,
the clinic can export the chain and check it without the server."""

import json
import subprocess
import sys
from datetime import UTC
from pathlib import Path

import pytest
from apps.audit.chain import chain_hash, digest_of, verify
from apps.audit.models import AuditEvent
from apps.audit.services import audit_maintenance, record
from athenop_shared.enums import EventType
from rest_framework.test import APIClient

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "verify_audit_export.py"


@pytest.fixture
def c():
    return APIClient()


def test_events_are_numbered_and_linked_in_order(db, patient):

    first = record(EventType.DOCUMENT_UPLOADED, patient=patient, target=patient, detail="one")
    second = record(EventType.DOCUMENT_UPLOADED, patient=patient, target=patient, detail="two")
    third = record(EventType.CONSENT_REVOKED, patient=patient, target=patient, detail="three")
    assert [first.seq, second.seq, third.seq] == [1, 2, 3]
    assert first.prev_hash == "" and second.prev_hash == first.hash and third.prev_hash == second.hash
    for event in (first, second, third):
        assert event.event_hash == digest_of(event)
        assert event.hash == chain_hash(event.seq, event.prev_hash, event.event_hash)
    report = verify(AuditEvent.objects.order_by("seq"))
    assert report.ok and report.events == 3 and report.head == third.hash
    assert report.first_at == first.occurred_at and report.last_at == third.occurred_at
    assert report.first_at.tzinfo == UTC


def test_a_changed_event_breaks_the_chain_from_that_point(db, patient):
    events = [record(EventType.DOCUMENT_UPLOADED, patient=patient, target=patient, detail=f"e{i}") for i in range(4)]
    with audit_maintenance():  # what someone with database access would have to do first
        AuditEvent.objects.filter(pk=events[1].pk).update(detail="rewritten")
    report = verify(AuditEvent.objects.order_by("seq"))
    assert not report.ok and report.broken_at == 2
    assert any("fields of event 2 were changed" in p for p in report.problems)


def test_a_removed_event_breaks_the_chain(db, patient):
    events = [record(EventType.DOCUMENT_UPLOADED, patient=patient, target=patient, detail=f"e{i}") for i in range(4)]
    with audit_maintenance():
        AuditEvent.objects.filter(pk=events[2].pk).delete()
    report = verify(AuditEvent.objects.order_by("seq"))
    assert not report.ok and report.broken_at == 4  # the first event after the gap
    assert any("missing" in p or "link" in p for p in report.problems)


def test_an_edited_hash_does_not_hide_a_changed_event(db, patient):
    events = [record(EventType.DOCUMENT_UPLOADED, patient=patient, target=patient, detail=f"e{i}") for i in range(3)]
    with audit_maintenance():
        AuditEvent.objects.filter(pk=events[1].pk).update(detail="rewritten", event_hash=digest_of(events[0]))
    report = verify(AuditEvent.objects.order_by("seq"))
    assert not report.ok and report.broken_at == 2


def test_the_same_fields_give_the_same_digest_whatever_the_time_zone():
    """The server may run with any TIME_ZONE; the digest always uses UTC."""
    from datetime import UTC, datetime
    from zoneinfo import ZoneInfo

    from apps.audit.chain import event_digest

    base = dict(
        event_type="DOCUMENT_UPLOADED",
        outcome="SUCCESS",
        target_ref="Document:1",
        target_label="Vaccination record",
        reason="",
        detail="x",
        client_ip=None,
    )
    a = event_digest(occurred_at=datetime(2027, 1, 2, 12, 0, tzinfo=UTC), **base)
    b = event_digest(occurred_at=datetime(2027, 1, 2, 13, 0, tzinfo=ZoneInfo("Europe/Brussels")), **base)
    assert a == b


def test_chain_report_and_export_for_a_clinic_admin(c, db, clinic_admin, clinician, patient, other_patient, document):
    from apps.consent.tests.test_journey import login, request_body

    login(c, clinician)
    assert c.post("/api/access-requests", request_body(patient, document), format="json").status_code == 201
    login(c, clinic_admin)
    r = c.get("/api/audit-chain")
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["ok"] is True and body["events"] >= 1 and body["own_events"] >= 1
    assert len(body["head"]) == 64 and body["problems"] == []

    export = c.get("/api/audit-chain/export")
    assert export.status_code == 200
    assert export["Content-Disposition"].startswith('attachment; filename="athenop-audit-chain-')
    assert export["Cache-Control"] == "no-store, private"
    data = export.json()
    assert data["format"] == "athenop-audit-chain/1" and data["chain_ok"] is True
    own = [e for e in data["events"] if e["scope"] == "own"]
    other = [e for e in data["events"] if e["scope"] == "other"]
    assert own and other  # the chain includes everyone's events, so a gap would show
    assert all(set(e) == {"seq", "prev_hash", "event_hash", "hash", "scope"} for e in other)  # nothing of others
    assert all(e["organisation_id"] for e in own)
    assert data["events"][-1]["hash"] == data["head"] == body["head"]


def test_only_clinic_admins_and_platform_admins_see_the_chain(c, db, patient, clinician, other_clinician):
    from apps.consent.tests.test_journey import login

    for who in (patient, clinician, other_clinician):
        login(c, who)
        assert c.get("/api/audit-chain").status_code == 403
        assert c.get("/api/audit-chain/export").status_code == 403


def test_export_verifies_offline_with_the_script_and_a_tampered_copy_does_not(
    c, db, clinic_admin, clinic_a, patient, tmp_path
):
    from apps.consent.tests.test_journey import login

    record(EventType.DOCUMENT_UPLOADED, patient=patient, organisation=clinic_a, target=patient, detail="before")
    record(EventType.DOCUMENT_UPLOADED, patient=patient, target=patient, detail="another clinic's business")
    login(c, clinic_admin)
    data = c.get("/api/audit-chain/export").json()
    good = tmp_path / "chain.json"
    good.write_text(json.dumps(data), encoding="utf-8")
    run = lambda path, *extra: subprocess.run(  # noqa: E731
        [sys.executable, str(SCRIPT), str(path), *extra], capture_output=True, text=True, check=False
    )
    assert run(good).returncode == 0
    assert run(good, "--expect-head", data["head"]).returncode == 0
    assert run(good, "--expect-head", "0" * 64).returncode == 1  # not the head that was saved earlier

    cut = json.loads(good.read_text(encoding="utf-8"))
    del cut["events"][0]  # the first event removed from the copy
    cut_file = tmp_path / "cut.json"
    cut_file.write_text(json.dumps(cut), encoding="utf-8")
    result = run(cut_file)
    assert result.returncode == 1 and "BROKEN" in result.stdout

    edited = json.loads(good.read_text(encoding="utf-8"))
    own = next(e for e in edited["events"] if e["scope"] == "own")
    own["detail"] = "something else"
    edited_file = tmp_path / "edited.json"
    edited_file.write_text(json.dumps(edited), encoding="utf-8")
    result = run(edited_file)
    assert result.returncode == 1 and "fields were changed" in result.stdout

    not_export = tmp_path / "nope.json"
    not_export.write_text("{}", encoding="utf-8")
    assert run(not_export).returncode == 2


def test_a_demo_reset_starts_a_new_chain_at_one(db, patient):

    record(EventType.DOCUMENT_UPLOADED, patient=patient, target=patient, detail="old")
    record(EventType.DOCUMENT_UPLOADED, patient=patient, target=patient, detail="old")
    with audit_maintenance():
        AuditEvent.objects.all().delete()
    fresh = record(EventType.ACCESS_REQUESTED, patient=patient, target=patient, detail="new")
    assert fresh.seq == 1 and fresh.prev_hash == ""
    assert verify(AuditEvent.objects.order_by("seq")).ok
