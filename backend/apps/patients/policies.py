"""Who may see a patient? Deny by default; existence is never revealed (404)."""

from apps.website.exceptions import ApiError
from athenop_shared.enums import ErrorCode, LinkStatus
from rest_framework import status


def linked_patients_for(user):
    """Patients the user's active clinic memberships are linked to. Empty for patients themselves."""
    from .models import PatientLink

    org_ids = list(user.memberships.filter(is_active=True).values_list("organisation_id", flat=True))
    if not org_ids:
        return PatientLink.objects.none()
    return (
        PatientLink.objects.filter(organisation_id__in=org_ids, status=LinkStatus.ACTIVE.value)
        .select_related("patient", "organisation")
        .order_by("patient__display_name")
    )


def can_view_patient(user, patient) -> bool:
    if user.patient_profile_or_none() is not None:
        return user.patient_profile_or_none().pk == patient.pk
    return linked_patients_for(user).filter(patient=patient, organisation__status="ACTIVE").exists()


def get_patient_or_404(user, patient_id):
    from .models import PatientProfile

    try:
        patient = PatientProfile.objects.get(pk=patient_id)
    except (PatientProfile.DoesNotExist, ValueError, TypeError) as exc:  # malformed id == not found
        raise ApiError(ErrorCode.NOT_FOUND, status.HTTP_404_NOT_FOUND) from exc
    if not can_view_patient(user, patient):
        raise ApiError(ErrorCode.NOT_FOUND, status.HTTP_404_NOT_FOUND)  # same answer as "does not exist"
    return patient
