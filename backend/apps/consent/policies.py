"""Authorisation rules for the consent chain. Deny by default. Never reveal existence (404)."""

from __future__ import annotations

from datetime import datetime

from apps.website.exceptions import ApiError
from athenop_shared.enums import ErrorCode, LinkStatus, MembershipRole, RequestStatus
from athenop_shared.rules import grant_is_currently_valid
from rest_framework import status


def _active_clinic_memberships(user):
    return user.memberships.filter(is_active=True, organisation__status="ACTIVE")


def _clinic_is_linked_to_patient(organisation_id, patient) -> bool:
    return patient.links.filter(organisation_id=organisation_id, status=LinkStatus.ACTIVE.value).exists()


def request_creation_check(*, user, patient, document, organisation_id) -> bool:
    """The five checks of journey step 2, in order. Pure reads; the service audits the refusal."""
    if not user.is_active:
        return False
    membership = user.active_membership(organisation_id) if organisation_id else None
    allowed_roles = {MembershipRole.CLINICIAN.value, MembershipRole.CLINIC_ADMIN.value}
    if membership is None or membership.role not in allowed_roles:
        return False
    organisation = membership.organisation
    if not organisation.is_active:
        return False
    if not _clinic_is_linked_to_patient(organisation.pk, patient):
        return False
    return document.patient_id == patient.pk


def may_act_as_clinician(user, organisation_id) -> bool:
    """Active user + active membership (CLINICIAN or CLINIC_ADMIN) in an active clinic."""
    membership = user.active_membership(organisation_id) if organisation_id else None
    return membership is not None and membership.organisation.is_active and user.is_active


def may_decide(user, access_request) -> bool:
    profile = user.patient_profile_or_none()
    return profile is not None and profile.pk == access_request.patient_id


def may_revoke(user, grant) -> bool:
    """Only the patient who approved the grant (and who is still its patient) may revoke it."""
    profile = user.patient_profile_or_none()
    return profile is not None and grant.approved_by_id == user.id and grant.request.patient_id == profile.pk


def can_see_request(user, access_request) -> bool:
    profile = user.patient_profile_or_none()
    if profile is not None and profile.pk == access_request.patient_id:
        return True
    return access_request.requester_id == user.id and may_act_as_clinician(user, access_request.organisation_id)


def get_request_or_404(user, request_id):
    from .models import AccessRequest

    try:
        obj = AccessRequest.objects.select_related("patient", "document", "requester", "organisation", "grant").get(
            pk=request_id
        )
    except (AccessRequest.DoesNotExist, ValueError, TypeError) as exc:
        raise ApiError(ErrorCode.NOT_FOUND, status.HTTP_404_NOT_FOUND) from exc
    if not can_see_request(user, obj):
        raise ApiError(ErrorCode.NOT_FOUND, status.HTTP_404_NOT_FOUND)
    return obj


def get_grant_or_404_for_patient(user, grant_id):
    from .models import ConsentGrant

    try:
        grant = ConsentGrant.objects.select_related("request").get(pk=grant_id)
    except (ConsentGrant.DoesNotExist, ValueError, TypeError) as exc:
        raise ApiError(ErrorCode.NOT_FOUND, status.HTTP_404_NOT_FOUND) from exc
    if not may_revoke(user, grant):
        raise ApiError(ErrorCode.NOT_FOUND, status.HTTP_404_NOT_FOUND)
    return grant


def currently_valid_grant(*, user, document, now: datetime):
    """A clinician may read a document only through an ACTIVE, unrevoked, in-window grant
    whose request they made themselves while still an active member of that clinic."""
    if user.patient_profile_or_none() is not None:
        return None
    candidates = (
        document.access_requests.select_related("grant", "organisation")
        .filter(requester_id=user.id, status=RequestStatus.APPROVED.value, grant__isnull=False)
        .order_by("-created_at")
    )
    for req in candidates:
        grant = req.grant
        if grant_is_currently_valid(
            status=grant.status,
            revoked_at=grant.revoked_at,
            starts_at=grant.starts_at,
            expires_at=grant.expires_at,
            now=now,
        ):
            if may_act_as_clinician(user, req.organisation_id):
                return grant
    return None
