"""T10/T11/T14 end-to-end: the shared ApiClient against a real running Django (live_server).

This is the blueprint's "whole journey" integration layer: request -> approve -> QR ->
verify -> download -> revoke -> denied, plus a demo reset returning to a clean state.
"""

import pytest
from django.core.management import call_command

from athenop_shared.client import ApiClient
from athenop_shared.enums import Decision
from athenop_shared.rules import ApiError

pytestmark = pytest.mark.django_db

PASSWORD = "Live-Demo-2026!"


@pytest.fixture(scope="module")
def settings_fixture():
    pass


def test_whole_journey_against_a_live_server(live_server, db, settings):
    import asyncio
    from datetime import UTC, datetime, timedelta

    from django.test.utils import override_settings

    settings.DEMO_PASSWORD = PASSWORD
    with override_settings(DEMO_PASSWORD=PASSWORD):
        call_command("seed_demo", "--reset", verbosity=0)

        async def run():
            base = live_server.url
            patient, clinician, other = ApiClient(base), ApiClient(base), ApiClient(base)
            try:
                assert (await patient.health())["status"] == "ok"
                me = await patient.login("patient@demo.test", PASSWORD)
                assert me.is_patient
                docs = await patient.list_documents()
                assert docs
                cm = await clinician.login("clinician@demo.test", PASSWORD)
                assert cm.has_role("CLINICIAN")
                await other.login("kim@demo.test", PASSWORD)  # a clinician of another clinic
                alex = (await clinician.list_patients())[0]
                expiry = (datetime.now(UTC) + timedelta(days=3)).isoformat()
                req = await clinician.create_access_request(
                    patient_id=alex.id, document_id=docs[0].id, purpose="TREATMENT", requested_expiry=expiry
                )
                assert req.status == "PENDING"
                inbox = await patient.list_access_requests("PENDING")
                assert [r.id for r in inbox] == [req.id]
                grant = (await patient.decide(req.id, Decision.APPROVE)).grant
                assert grant.status == "ACTIVE"
                token = (await patient.create_challenge(grant.id)).token
                denied = await other.verify(token)
                assert denied.result == "DENIED"
                verified = await clinician.verify(token)
                assert verified.verified and verified.document.id == docs[0].id
                content, headers = await clinician.download_document(verified.content_url)
                assert content.startswith(b"%PDF") and len(headers["sha256"]) == 64
                replay = await clinician.verify(token)
                assert replay.reason == "CHALLENGE_ALREADY_USED"
                second = (await patient.create_challenge(grant.id)).token
                await patient.revoke_consent(grant.id)
                after = await clinician.verify(second)
                assert after.result == "DENIED" and after.reason == "GRANT_REVOKED"  # the first success target
                events = await patient.list_audit_events()
                assert {
                    "ACCESS_REQUESTED",
                    "ACCESS_APPROVED",
                    "VERIFICATION_VERIFIED",
                    "CONSENT_REVOKED",
                    "VERIFICATION_DENIED",
                } <= {e.event_type for e in events}
                try:
                    await clinician.download_document(f"/api/documents/{docs[0].id}/content")  # denied read -> audited
                except ApiError:
                    pass
                admin = ApiClient(base)
                await admin.login("admin@demo.test", PASSWORD)
                clinic_events = await admin.list_audit_events()  # every stored reason code must validate (T23)
                assert any(e.reason == "NO_VALID_GRANT" for e in clinic_events)
                await admin.aclose()
            finally:
                await asyncio.gather(*[c.aclose() for c in (patient, clinician, other)])

        asyncio.run(run())


@pytest.mark.django_db(transaction=True)
def test_demo_reset_returns_to_clean_state(settings):
    from datetime import UTC, datetime, timedelta

    from django.test.utils import override_settings

    from apps.accounts.models import User
    from apps.audit.models import AuditEvent
    from apps.consent.models import AccessRequest

    with override_settings(DEMO_PASSWORD=PASSWORD):
        call_command("seed_demo", "--reset", verbosity=0)
        assert User.objects.filter(email__endswith="@demo.test").count() == 5  # no platform admin without the flag
        AccessRequest.objects.create(  # dirty state
            patient=__import__("apps.patients.models", fromlist=["PatientProfile"]).PatientProfile.objects.get(
                patient_ref="PAT-DEMO-0001"
            ),
            document=__import__("apps.documents.models", fromlist=["Document"]).Document.objects.first(),
            requester=User.objects.get(email="clinician@demo.test"),
            organisation=__import__(
                "apps.organisations.models", fromlist=["Organisation"]
            ).Organisation.objects.first(),
            purpose="TREATMENT",
            requested_expiry=datetime.now(UTC) + timedelta(days=1),
        )
        call_command("seed_demo", "--reset", verbosity=0)
        assert AccessRequest.objects.count() == 0
        assert AuditEvent.objects.filter(event_type="DEMO_RESET").count() == 1  # the new generation marks its own start
        assert AuditEvent.objects.count() >= 2  # append-only: the reset itself stays recorded
