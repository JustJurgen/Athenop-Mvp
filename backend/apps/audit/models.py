"""Append-only audit log.

Nothing in the application can update or delete an AuditEvent: the model
refuses it in Python AND the database refuses it with triggers (T21). The only
way to clear the log is the `seed_demo --reset` maintenance command, which drops
and recreates the triggers inside one transaction and records a DEMO_RESET event.
"""

from __future__ import annotations

import uuid

from athenop_shared.enums import EventType, Outcome, ReasonCode
from django.db import models


class AuditAppendOnlyError(RuntimeError):
    pass


class AuditEventManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().select_related("actor", "organisation", "patient")


class AuditEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    occurred_at = models.DateTimeField(db_index=True)
    event_type = models.CharField(max_length=40, choices=[(e.value, e.name) for e in EventType])
    outcome = models.CharField(
        max_length=10, choices=[(o.value, o.name) for o in Outcome], default=Outcome.SUCCESS.value
    )
    actor = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.PROTECT, related_name="audit_events"
    )
    organisation = models.ForeignKey(
        "organisations.Organisation", null=True, blank=True, on_delete=models.PROTECT, related_name="audit_events"
    )
    patient = models.ForeignKey(
        "patients.PatientProfile", null=True, blank=True, on_delete=models.PROTECT, related_name="audit_events"
    )
    target_ref = models.CharField(max_length=80, blank=True, default="")  # e.g. "Document:<uuid>" - never content
    target_label = models.CharField(max_length=120, blank=True, default="")  # human label, e.g. a document title
    reason = models.CharField(max_length=40, blank=True, default="", choices=[(r.value, r.name) for r in ReasonCode])
    detail = models.CharField(
        max_length=200, blank=True, default=""
    )  # short, safe text; never secrets or clinical content
    client_ip = models.GenericIPAddressField(null=True, blank=True)

    objects = AuditEventManager()

    class Meta:
        ordering = ["-occurred_at", "-created_at"]
        indexes = [
            models.Index(fields=["patient", "occurred_at"]),
            models.Index(fields=["organisation", "occurred_at"]),
            models.Index(fields=["event_type", "occurred_at"]),
        ]

    # -- append-only in Python ------------------------------------------------
    def save(self, *args, **kwargs):
        # A fetched (existing) event has _state.adding == False. Only brand-new events may be saved.
        if not self._state.adding or kwargs.get("force_update"):
            raise AuditAppendOnlyError("AuditEvent is append-only: update refused")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):  # pragma: no cover - covered by T21
        raise AuditAppendOnlyError("AuditEvent is append-only: delete refused")

    def __str__(self) -> str:
        return f"{self.occurred_at.isoformat()} {self.event_type} {self.outcome}"

    @property
    def actor_display(self) -> str:
        if self.actor_id is None:
            return "System"
        return self.actor.full_name
