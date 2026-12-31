"""Business actions: ONE action, ONE transaction, and the audit event is written inside it."""

from __future__ import annotations

from apps.audit.services import record
from apps.website.exceptions import ApiError
from athenop_shared.enums import Decision, ErrorCode, EventType, GrantStatus, Outcome, ReasonCode, RequestStatus
from athenop_shared.rules import RuleError, apply_decision, request_expiry_is_valid
from django.db import transaction
from django.utils import timezone
from rest_framework import status

from .models import AccessRequest, ConsentGrant
from .policies import get_request_or_404, may_decide, request_creation_check


def _resolve_patient_document(user, patient_id, document_id):
    from apps.documents.models import Document
    from apps.patients.models import PatientProfile

    try:
        patient = PatientProfile.objects.get(pk=patient_id)
        document = Document.objects.select_related("patient").get(pk=document_id)
    except (PatientProfile.DoesNotExist, Document.DoesNotExist, ValueError, TypeError) as exc:
        # Same answer as "not allowed": existence is never revealed.
        raise ApiError(ErrorCode.NOT_FOUND, status.HTTP_404_NOT_FOUND) from exc
    return patient, document


def create_request(*, actor, data, client_ip=None) -> AccessRequest:
    """Journey steps 2-3. The five checks run BEFORE anything is saved.

    A denial is audited WITHOUT creating a row, and that audit event must survive
    the failing request - so it is written in its own transaction before raising.
    The happy path (row + success event) runs in one transaction.
    """
    now = timezone.now()
    patient, document = _resolve_patient_document(actor, data.patient_id, data.document_id)

    # Which clinic? The clinician's active membership that is linked to this patient.
    from athenop_shared.enums import LinkStatus  # local: keeps the module import order simple

    org_ids = list(
        actor.memberships.filter(is_active=True, organisation__status="ACTIVE").values_list(
            "organisation_id", flat=True
        )
    )
    linked_org_ids = set(
        patient.links.filter(organisation_id__in=org_ids, status=LinkStatus.ACTIVE.value).values_list(
            "organisation_id", flat=True
        )
    )
    organisation_id = next((o for o in org_ids if o in linked_org_ids), None)

    allowed = organisation_id is not None and request_creation_check(
        user=actor, patient=patient, document=document, organisation_id=organisation_id
    )
    if not allowed:
        with transaction.atomic():  # own transaction: the caller's request fails, this event persists
            record(
                EventType.ACCESS_REQUESTED,
                actor=actor,
                patient=patient,
                outcome=Outcome.DENIED,
                reason=ReasonCode.REQUEST_REFUSED,
                client_ip=client_ip,
                occurred_at=now,
                detail="Request refused by policy",
            )
        raise ApiError(ErrorCode.REQUEST_DENIED)

    if not request_expiry_is_valid(data.requested_expiry, now):
        raise ApiError(
            ErrorCode.VALIDATION_ERROR, message="requested_expiry must be in the future (and within one year)."
        )

    with transaction.atomic():
        return _insert_request(
            actor=actor,
            data=data,
            patient=patient,
            document=document,
            organisation_id=organisation_id,
            client_ip=client_ip,
            now=now,
        )


def _insert_request(*, actor, data, patient, document, organisation_id, client_ip, now) -> AccessRequest:
    from apps.organisations.models import Organisation

    organisation = Organisation.objects.get(pk=organisation_id)
    access_request = AccessRequest.objects.create(
        patient=patient,
        document=document,
        requester=actor,
        organisation=organisation,
        purpose=str(data.purpose),
        requested_expiry=data.requested_expiry,
        status=RequestStatus.PENDING.value,
    )
    record(
        EventType.ACCESS_REQUESTED,
        actor=actor,
        organisation=organisation,
        patient=patient,
        target=document,
        client_ip=client_ip,
        occurred_at=now,
        detail=f"Request {access_request.id} for {data.purpose}",
    )
    return access_request


@transaction.atomic
def decide(*, actor, request_id, decision: str, note: str | None, client_ip=None):
    """Journey steps 4-5. Locks the row, applies the pure rule, writes exactly one outcome."""
    now = timezone.now()
    access_request = get_request_or_404(actor, request_id)
    if not may_decide(actor, access_request):
        raise ApiError(ErrorCode.NOT_FOUND, status.HTTP_404_NOT_FOUND)

    locked = (
        AccessRequest.objects.select_for_update()
        .select_related("patient", "document", "requester", "organisation")
        .get(pk=access_request.pk)
    )
    try:
        new_status = apply_decision(locked.status, decision)
    except RuleError as exc:
        raise ApiError(ErrorCode.REQUEST_NOT_PENDING, status.HTTP_409_CONFLICT) from exc  # T17: decide twice

    locked.status = new_status
    locked.decided_at = now
    locked.decision_note = (note or "").strip()[:280]
    locked.save(update_fields=["status", "decided_at", "decision_note"])

    grant = None
    if Decision(decision) is Decision.APPROVE:
        grant = ConsentGrant.objects.create(
            request=locked,
            approved_by=actor,
            starts_at=now,
            expires_at=locked.requested_expiry,
            status=GrantStatus.ACTIVE.value,
        )
        event = EventType.ACCESS_APPROVED
    elif Decision(decision) is Decision.DECLINE:
        event = EventType.ACCESS_DECLINED
    else:
        event = EventType.ACCESS_CANCELLED
    record(
        event,
        actor=actor,
        patient=locked.patient,
        organisation=locked.organisation,
        target=locked.document,
        client_ip=client_ip,
        occurred_at=now,
        detail=f"Request {locked.id} -> {new_status}",
    )
    return locked, grant


@transaction.atomic
def revoke_grant(*, actor, grant_id, client_ip=None):
    """Journey step 9. Takes effect at once; there is no cache. Revoking twice is harmless."""
    from .policies import get_grant_or_404_for_patient

    now = timezone.now()
    grant = get_grant_or_404_for_patient(actor, grant_id)
    locked = (
        ConsentGrant.objects.select_for_update()
        .select_related("request__document", "request__organisation", "request__patient")
        .get(pk=grant.pk)
    )
    if locked.status == GrantStatus.REVOKED.value and locked.revoked_at is not None:
        return locked  # same answer, no second event
    locked.status = GrantStatus.REVOKED.value
    locked.revoked_at = now
    locked.save(update_fields=["status", "revoked_at"])
    record(
        EventType.CONSENT_REVOKED,
        actor=actor,
        patient=locked.request.patient,
        organisation=locked.request.organisation,
        target=locked.request.document,
        client_ip=client_ip,
        occurred_at=now,
        detail=f"Grant {locked.id} revoked",
    )
    return locked
