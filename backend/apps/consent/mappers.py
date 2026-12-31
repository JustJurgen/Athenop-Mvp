"""Model -> shared view models (the API contract)."""

from apps.documents.mappers import document_to_view
from athenop_shared.schemas import AccessRequestView, ConsentGrantView, PatientSummary, PublicRef


def request_to_view(obj) -> AccessRequestView:
    return AccessRequestView(
        id=obj.id,
        status=obj.status,
        purpose=obj.purpose,
        requested_expiry=obj.requested_expiry,
        created_at=obj.created_at,
        decided_at=obj.decided_at,
        patient=PatientSummary(
            id=obj.patient_id, patient_ref=obj.patient.patient_ref, display_name=obj.patient.display_name
        ),
        document=document_to_view(obj.document),
        requester=PublicRef(id=obj.requester_id, name=obj.requester.full_name),
        organisation=PublicRef(id=obj.organisation_id, name=obj.organisation.name),
        decision_note=obj.decision_note or None,
    )


def grant_to_view(grant) -> ConsentGrantView:
    return ConsentGrantView(
        id=grant.id,
        status=grant.status,
        starts_at=grant.starts_at,
        expires_at=grant.expires_at,
        revoked_at=grant.revoked_at,
        request=request_to_view(grant.request),
    )
