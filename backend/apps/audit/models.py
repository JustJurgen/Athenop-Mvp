"""Append-only audit log.

Nothing in the application can update or delete an AuditEvent: the model
refuses it in Python AND the database refuses it with triggers (T21). The only
way to clear the log is the `seed_demo --reset` maintenance command, which drops
and recreates the triggers inside one transaction and records a DEMO_RESET event.
"""

from __future__ import annotations

import uuid

from athenop_shared.enums import EventType, Outcome, ReasonCode
from django.db import connection, models

from .chain import HASH_LENGTH, chain_hash, digest_of

# PostgreSQL only: serialises audit appends inside the caller's transaction, so two actions at the same
# moment can never build on the same previous event. SQLite (the local demo) serialises writers itself.
CHAIN_LOCK_ID = 7_410_001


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
    # -- hash chain (see chain.py): filled by save(), never edited afterwards -------------------
    seq = models.PositiveBigIntegerField(editable=False)
    prev_hash = models.CharField(max_length=HASH_LENGTH, blank=True, default="", editable=False)
    event_hash = models.CharField(max_length=HASH_LENGTH, editable=False)
    hash = models.CharField(max_length=HASH_LENGTH, editable=False)

    objects = AuditEventManager()

    class Meta:
        ordering = ["-occurred_at", "-created_at"]
        indexes = [
            models.Index(fields=["patient", "occurred_at"]),
            models.Index(fields=["organisation", "occurred_at"]),
            models.Index(fields=["event_type", "occurred_at"]),
        ]
        constraints = [models.UniqueConstraint(fields=["seq"], name="audit_event_seq_unique")]

    # -- append-only in Python ------------------------------------------------
    def save(self, *args, **kwargs):
        # A fetched (existing) event has _state.adding == False. Only brand-new events may be saved.
        if not self._state.adding or kwargs.get("force_update"):
            raise AuditAppendOnlyError("AuditEvent is append-only: update refused")
        self._link_to_chain()
        return super().save(*args, **kwargs)

    def _link_to_chain(self) -> None:
        """Give this event the next sequence number and the hash of the newest event."""
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(%s)", [CHAIN_LOCK_ID])
        last = AuditEvent.objects.order_by("-seq").values_list("seq", "hash").first()
        self.seq = (last[0] + 1) if last else 1
        self.prev_hash = last[1] if last else ""
        self.event_hash = digest_of(self)
        self.hash = chain_hash(self.seq, self.prev_hash, self.event_hash)

    def delete(self, *args, **kwargs):  # pragma: no cover - covered by T21
        raise AuditAppendOnlyError("AuditEvent is append-only: delete refused")

    def __str__(self) -> str:
        return f"{self.occurred_at.isoformat()} {self.event_type} {self.outcome}"

    @property
    def actor_display(self) -> str:
        if self.actor_id is None:
            return "System"
        return self.actor.full_name
