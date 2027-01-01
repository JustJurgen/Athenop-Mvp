"""Hash chain over the audit log.

Every audit event carries the hash of the event before it. Change or remove one event and every
later hash no longer matches, so a copy of the log can be checked against a hash that was saved
earlier. This gives the property a blockchain is used for (tamper-evidence, independent
verification) without putting personal data on a public ledger.

    event_hash = SHA-256(canonical JSON of the event's fields)
    hash       = SHA-256(seq | prev_hash | event_hash)

`seq` starts at 1 and rises with every event; the first event has an empty `prev_hash`.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime

HASH_LENGTH = 64


def event_digest(
    *,
    occurred_at: datetime,
    event_type: str,
    outcome: str,
    actor_id=None,
    organisation_id=None,
    patient_id=None,
    target_ref: str,
    target_label: str,
    reason: str,
    detail: str,
    client_ip: str | None,
) -> str:
    at = occurred_at.astimezone(UTC).isoformat() if occurred_at.tzinfo else occurred_at.isoformat()
    payload = {
        "actor": str(actor_id or ""),
        "at": at,
        "detail": detail or "",
        "ip": client_ip or "",
        "org": str(organisation_id or ""),
        "outcome": outcome,
        "patient": str(patient_id or ""),
        "reason": reason or "",
        "target": target_ref or "",
        "label": target_label or "",
        "type": event_type,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def chain_hash(seq: int, prev_hash: str, event_hash: str) -> str:
    return hashlib.sha256(f"{seq}|{prev_hash}|{event_hash}".encode()).hexdigest()


def digest_of(event) -> str:
    """`event` is an AuditEvent (or its migration-time counterpart): the same fields, same order."""
    return event_digest(
        occurred_at=event.occurred_at,
        event_type=event.event_type,
        outcome=event.outcome,
        actor_id=event.actor_id,
        organisation_id=event.organisation_id,
        patient_id=event.patient_id,
        target_ref=event.target_ref,
        target_label=event.target_label,
        reason=event.reason,
        detail=event.detail,
        client_ip=event.client_ip,
    )


@dataclass
class ChainReport:
    ok: bool
    events: int
    first_at: datetime | None
    last_at: datetime | None
    head: str  # the hash of the newest event: save it, and later copies can be checked against it
    broken_at: int | None = None  # seq of the first event that does not match
    problems: list[str] = field(default_factory=list)


def verify(events_in_seq_order) -> ChainReport:
    """Recompute the whole chain. `events_in_seq_order` is any iterable ordered by seq."""
    prev_hash, expected_seq, first_at, last_at = "", 1, None, None
    count, broken_at, problems, head = 0, None, [], ""
    for event in events_in_seq_order:
        count += 1
        issues = []
        if event.seq != expected_seq:
            issues.append(f"seq {event.seq} follows {expected_seq - 1}: an event is missing or was reordered")
        if event.prev_hash != prev_hash:
            issues.append(f"event {event.seq} does not link to the hash of event {expected_seq - 1}")
        if event.event_hash != digest_of(event):
            issues.append(f"the fields of event {event.seq} were changed after it was written")
        if event.hash != chain_hash(event.seq, event.prev_hash, event.event_hash):
            issues.append(f"the chain hash of event {event.seq} does not match its own content")
        if issues and broken_at is None:
            broken_at = event.seq
        problems += issues
        prev_hash, expected_seq, head = event.hash, expected_seq + 1, event.hash
        first_at = first_at or event.occurred_at
        last_at = event.occurred_at
    return ChainReport(
        ok=not problems and broken_at is None,
        events=count,
        first_at=first_at,
        last_at=last_at,
        head=head,
        broken_at=broken_at,
        problems=problems[:20],
    )
