"""PatientProfile (1:1 with User) and PatientLink (which clinic may find which patient)."""

import uuid

from athenop_shared.enums import LinkStatus
from django.db import models


class PatientProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField("accounts.User", on_delete=models.PROTECT, related_name="patient_profile")
    patient_ref = models.CharField(max_length=32, unique=True)  # pseudonymous reference, never a national number
    display_name = models.CharField(max_length=120)
    birth_year = models.PositiveSmallIntegerField(null=True, blank=True)
    status = models.CharField(max_length=12, default="ACTIVE")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["display_name"]

    def __str__(self) -> str:
        return self.display_name


class PatientLink(models.Model):
    """ "This clinic knows this patient". Without an ACTIVE link a clinic cannot find the patient at all."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organisation = models.ForeignKey(
        "organisations.Organisation", on_delete=models.PROTECT, related_name="patient_links"
    )
    patient = models.ForeignKey(PatientProfile, on_delete=models.PROTECT, related_name="links")
    clinic_patient_ref = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(
        max_length=10, choices=[(s.value, s.name) for s in LinkStatus], default=LinkStatus.ACTIVE.value
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organisation", "patient"], name="uniq_link_org_patient")]
        indexes = [models.Index(fields=["patient", "status"]), models.Index(fields=["organisation", "status"])]
