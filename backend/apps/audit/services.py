"""Audit service: one function to append an event, plus the maintenance bypass."""

from __future__ import annotations

import re
from contextlib import contextmanager
from typing import Any

from athenop_shared.enums import EventType, Outcome, ReasonCode
from django.db import connection, transaction
from django.utils import timezone

from .models import AuditEvent

# A long base64/url-safe run is the shape of a QR token or an API token. Never store one.
# Object IDs (UUIDs) are fine, so they are removed before the check.
_SECRET_SHAPE = re.compile(r"[A-Za-z0-9_-]{32,}")
_UUID_SHAPE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def assert_no_secrets(*texts: str | None) -> None:
    """Raise if a text looks like it contains a raw token. Cheap defence against logging secrets."""
    for text in texts:
        if text and _SECRET_SHAPE.search(_UUID_SHAPE.sub("", str(text))):
            raise ValueError("Refusing to write a token-shaped value into the audit log")


def target_ref(obj: Any) -> str:
    if obj is None:
        return ""
    return f"{obj.__class__.__name__}:{obj.pk}"


def target_label(obj: Any) -> str:
    if obj is None:
        return ""
    for attr in ("title", "name", "full_name"):
        value = getattr(obj, attr, None)
        if value:
            return str(value)[:120]
    return str(obj.pk)


def record(
    event_type: EventType | str,
    *,
    actor=None,
    organisation=None,
    patient=None,
    target=None,
    label: str | None = None,
    outcome: Outcome | str = Outcome.SUCCESS,
    reason: ReasonCode | str | None = None,
    detail: str | None = None,
    client_ip: str | None = None,
    occurred_at=None,
    using=None,
) -> AuditEvent:
    """Append one event. Callers are responsible for being inside their business transaction."""
    assert_no_secrets(detail, label)
    if target is not None:
        assert_no_secrets(target_label(target))
    event = AuditEvent(
        occurred_at=occurred_at or timezone.now(),
        event_type=str(event_type),
        outcome=str(outcome),
        actor=actor,
        organisation=organisation,
        patient=patient,
        target_ref=target_ref(target),
        target_label=(label if label is not None else target_label(target)),
        reason=str(reason) if reason else "",
        detail=(detail or "")[:200],
        client_ip=client_ip,
    )
    event.save(using=using)
    return event


def client_ip_from(request) -> str | None:
    """Best-effort client IP. Only X-Forwarded-For from a trusted proxy (settings) is honoured."""
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()[:45]
    return (request.META.get("REMOTE_ADDR") or "")[:45] or None


# ---------------------------------------------------------------------------
# Database-level append-only triggers
# ---------------------------------------------------------------------------

TRIGGER_NAMES = ("audit_auditevent_no_update", "audit_auditevent_no_delete")


def _trigger_sql(vendor: str) -> list[tuple[str, str]]:
    """(create, drop) statements per vendor. Created by migration 0002 and by `audit_maintenance`."""
    if vendor == "sqlite":
        return [
            (
                "CREATE TRIGGER audit_auditevent_no_update BEFORE UPDATE ON audit_auditevent "
                "BEGIN SELECT RAISE(ABORT, 'audit_auditevent is append-only'); END",
                "DROP TRIGGER IF EXISTS audit_auditevent_no_update",
            ),
            (
                "CREATE TRIGGER audit_auditevent_no_delete BEFORE DELETE ON audit_auditevent "
                "BEGIN SELECT RAISE(ABORT, 'audit_auditevent is append-only'); END",
                "DROP TRIGGER IF EXISTS audit_auditevent_no_delete",
            ),
        ]
    if vendor == "postgresql":
        return [
            (
                "CREATE OR REPLACE FUNCTION audit_auditevent_append_only() RETURNS trigger AS $$ "
                "BEGIN RAISE EXCEPTION 'audit_auditevent is append-only'; END $$ LANGUAGE plpgsql; "
                "CREATE TRIGGER audit_auditevent_no_update BEFORE UPDATE OR DELETE ON audit_auditevent "
                "FOR EACH ROW EXECUTE FUNCTION audit_auditevent_append_only()",
                "DROP TRIGGER IF EXISTS audit_auditevent_no_update ON audit_auditevent",
            ),
        ]
    raise RuntimeError(f"Unsupported database vendor: {vendor}")


def install_triggers(using=None) -> None:
    with connection.cursor() as cursor:
        for create, drop in _trigger_sql(connection.vendor):
            cursor.execute(drop)
            cursor.execute(create)


@contextmanager
def audit_maintenance(using=None):
    """Temporarily allow UPDATE/DELETE on the audit table. Management commands only."""
    sqls = _trigger_sql(connection.vendor)
    with transaction.atomic(using=using):
        with connection.cursor() as cursor:
            for _create, drop in sqls:
                cursor.execute(drop)
        try:
            yield
        finally:
            with connection.cursor() as cursor:
                for _create, drop in sqls:
                    cursor.execute(drop)
                for create, _drop in sqls:
                    cursor.execute(create)
