"""The consent chain: a clinician's AccessRequest and the ConsentGrant created only on approval."""

import uuid

from athenop_shared.enums import GrantStatus, Purpose, RequestStatus
from django.db import models


class AccessRequest(models.Model):
    """One clinician asks to view ONE document, for ONE purpose, until ONE expiry."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.ForeignKey("patients.PatientProfile", on_delete=models.PROTECT, related_name="access_requests")
    document = models.ForeignKey("documents.Document", on_delete=models.PROTECT, related_name="access_requests")
    requester = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="access_requests")
    organisation = models.ForeignKey(
        "organisations.Organisation", on_delete=models.PROTECT, related_name="access_requests"
    )
    purpose = models.CharField(max_length=30, choices=[(p.value, p.name) for p in Purpose])
    requested_expiry = models.DateTimeField()
    status = models.CharField(
        max_length=12,
        choices=[(s.value, s.name) for s in RequestStatus],
        default=RequestStatus.PENDING.value,
        db_index=True,
    )
    decision_note = models.CharField(max_length=280, blank=True, default="")
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["patient", "status"]), models.Index(fields=["requester", "status"])]
        constraints = [
            models.CheckConstraint(name="ar_status_valid", check=models.Q(status__in=[s.value for s in RequestStatus])),
            models.CheckConstraint(
                name="ar_decided_has_time",
                check=models.Q(status="PENDING", decided_at__isnull=True) | ~models.Q(status="PENDING"),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.requester} -> {self.document} ({self.status})"

    @property
    def is_pending(self) -> bool:
        return self.status == RequestStatus.PENDING.value


class ConsentGrant(models.Model):
    """The permission. Exactly one per approved request (request is UNIQUE). Never edited after creation."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request = models.OneToOneField(AccessRequest, on_delete=models.PROTECT, related_name="grant")
    approved_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="approved_grants")
    starts_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    status = models.CharField(
        max_length=12, choices=[(s.value, s.name) for s in GrantStatus], default=GrantStatus.ACTIVE.value, db_index=True
    )
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "expires_at"])]
        constraints = [
            models.CheckConstraint(
                name="grant_expires_after_start", check=models.Q(expires_at__gt=models.F("starts_at"))
            ),
            models.CheckConstraint(
                name="grant_revoked_has_time",
                check=(models.Q(status="REVOKED", revoked_at__isnull=False))
                | models.Q(status="ACTIVE", revoked_at__isnull=True),
            ),
        ]

    def __str__(self) -> str:
        return f"grant {self.status} for {self.request}"

    @property
    def is_currently_valid(self) -> bool:
        """Convenience only. Authoritative checks use policies.currently_valid_grant with a passed clock."""
        from athenop_shared.rules import grant_is_currently_valid
        from django.utils import timezone

        return grant_is_currently_valid(
            status=self.status,
            revoked_at=self.revoked_at,
            starts_at=self.starts_at,
            expires_at=self.expires_at,
            now=timezone.now(),
        )
