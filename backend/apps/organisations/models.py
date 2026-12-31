"""A clinic (Organisation) and its staff (Membership)."""

import uuid

from athenop_shared.enums import MembershipRole, OrganisationStatus
from django.db import models


class Organisation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160)
    status = models.CharField(
        max_length=12,
        choices=[(s.value, s.name) for s in OrganisationStatus],
        default=OrganisationStatus.ACTIVE.value,
        db_index=True,
    )
    country = models.CharField(max_length=2, default="BE")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    @property
    def is_active(self) -> bool:
        return self.status == OrganisationStatus.ACTIVE.value


class Membership(models.Model):
    """Join table User <-> Organisation. The staff role is scoped to one clinic."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="memberships")
    organisation = models.ForeignKey(Organisation, on_delete=models.PROTECT, related_name="memberships")
    role = models.CharField(max_length=20, choices=[(r.value, r.name) for r in MembershipRole])
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "organisation"], name="uniq_membership_user_org")]
        indexes = [models.Index(fields=["organisation", "role", "is_active"])]

    def __str__(self) -> str:
        return f"{self.user} @ {self.organisation} ({self.role})"
