"""Metadata visibility: the owner, or a clinician with a currently valid grant."""

from apps.website.exceptions import ApiError
from athenop_shared.enums import ErrorCode
from rest_framework import status


def can_read_metadata(user, document, *, now=None) -> bool:
    owner = user.patient_profile_or_none()
    if owner is not None and owner.pk == document.patient_id:
        return True
    from apps.consent.policies import currently_valid_grant

    return currently_valid_grant(user=user, document=document, now=now) is not None


def get_document_or_404(user, document_id, *, now=None):
    from .models import Document

    try:
        document = Document.objects.select_related("patient", "issuer", "issuer_organisation").get(pk=document_id)
    except (Document.DoesNotExist, ValueError, TypeError) as exc:
        raise ApiError(ErrorCode.NOT_FOUND, status.HTTP_404_NOT_FOUND) from exc
    if not can_read_metadata(user, document, now=now):
        raise ApiError(ErrorCode.NOT_FOUND, status.HTTP_404_NOT_FOUND)
    return document
