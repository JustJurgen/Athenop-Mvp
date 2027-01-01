"""Lightweight view models for the Flet app.

These are plain dataclasses (standard library only) so the packaged iOS and
Android apps do not need compiled packages such as pydantic-core. The Django
side validates the same JSON with the Pydantic models in `schemas.py`; the
contract test (T23) proves that every API answer parses here too.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


def _dt(value: Any) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


@dataclass(frozen=True)
class PublicRef:
    id: str
    name: str

    @classmethod
    def from_dict(cls, d: dict | None) -> PublicRef | None:
        if not d:
            return None
        return cls(id=str(d.get("id", "")), name=str(d.get("name", "")))


@dataclass(frozen=True)
class PublicConfig:
    product: str
    version: str
    demo_mode: bool
    demo_accounts: list[str] = field(default_factory=list)
    challenge_ttl_seconds: int = 300
    demo_banner: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> PublicConfig:
        return cls(
            product=str(d.get("product", "AthenOp")),
            version=str(d.get("version", "")),
            demo_mode=bool(d.get("demo_mode", False)),
            demo_accounts=[str(a) for a in d.get("demo_accounts", [])],
            challenge_ttl_seconds=int(d.get("challenge_ttl_seconds", 300)),
            demo_banner=str(d.get("demo_banner", "")),
        )


@dataclass(frozen=True)
class MeView:
    id: str
    email: str
    full_name: str
    is_patient: bool
    patient_ref: str | None
    memberships: list[dict]

    @classmethod
    def from_dict(cls, d: dict) -> MeView:
        return cls(
            id=str(d["id"]),
            email=str(d.get("email", "")),
            full_name=str(d.get("full_name", "")),
            is_patient=bool(d.get("is_patient", False)),
            patient_ref=d.get("patient_ref"),
            memberships=[dict(m) for m in d.get("memberships", [])],
        )

    def has_role(self, role: str) -> bool:
        return any(m.get("role") == role and m.get("is_active", False) for m in self.memberships)

    def organisation_id_for(self, role: str | None = None) -> str | None:
        for m in self.memberships:
            if m.get("is_active", False) and (role is None or m.get("role") == role):
                return str(m.get("organisation_id"))
        return None


@dataclass(frozen=True)
class PatientDocumentRef:
    """Enough to choose ONE document to request: never content, never a path."""

    id: str
    title: str
    doc_type: str
    source: str

    @classmethod
    def from_dict(cls, d: dict) -> PatientDocumentRef:
        return cls(
            id=str(d["id"]),
            title=str(d.get("title", "")),
            doc_type=str(d.get("doc_type", "")),
            source=str(d.get("source", "")),
        )

    @property
    def source_label(self) -> str:
        return "Clinician / clinic issued" if self.source == "PROVIDER_ISSUED" else "Uploaded by patient"


@dataclass(frozen=True)
class PatientSummary:
    id: str
    patient_ref: str
    display_name: str
    clinic_patient_ref: str | None = None
    documents: tuple[PatientDocumentRef, ...] = ()

    @classmethod
    def from_dict(cls, d: dict) -> PatientSummary:
        return cls(
            id=str(d["id"]),
            patient_ref=str(d.get("patient_ref", "")),
            display_name=str(d.get("display_name", "")),
            clinic_patient_ref=d.get("clinic_patient_ref"),
            documents=tuple(PatientDocumentRef.from_dict(x) for x in d.get("documents", []) or []),
        )


@dataclass(frozen=True)
class DocumentView:
    id: str
    title: str
    doc_type: str
    source: str
    sha256: str
    size_bytes: int
    issued_on: str | None
    issuer: PublicRef | None
    issuer_organisation: PublicRef | None
    created_at: datetime | None = None

    @classmethod
    def from_dict(cls, d: dict) -> DocumentView:
        return cls(
            id=str(d["id"]),
            title=str(d.get("title", "")),
            doc_type=str(d.get("doc_type", "")),
            source=str(d.get("source", "")),
            sha256=str(d.get("sha256", "")),
            size_bytes=int(d.get("size_bytes", 0)),
            issued_on=d.get("issued_on"),
            issuer=PublicRef.from_dict(d.get("issuer")),
            issuer_organisation=PublicRef.from_dict(d.get("issuer_organisation")),
            created_at=_dt(d.get("created_at")),
        )

    @property
    def source_label(self) -> str:
        return "Clinician / clinic issued" if self.source == "PROVIDER_ISSUED" else "Uploaded by patient"


@dataclass(frozen=True)
class AccessRequestView:
    id: str
    status: str
    purpose: str
    requested_expiry: datetime
    created_at: datetime | None
    decided_at: datetime | None
    patient: PatientSummary | None
    document: DocumentView | None
    requester: PublicRef | None
    organisation: PublicRef | None
    decision_note: str | None = None

    @classmethod
    def from_dict(cls, d: dict) -> AccessRequestView:
        return cls(
            id=str(d["id"]),
            status=str(d.get("status", "")),
            purpose=str(d.get("purpose", "")),
            requested_expiry=_dt(d["requested_expiry"]),  # type: ignore[arg-type]
            created_at=_dt(d.get("created_at")),
            decided_at=_dt(d.get("decided_at")),
            patient=PatientSummary.from_dict(d["patient"]) if d.get("patient") else None,
            document=DocumentView.from_dict(d["document"]) if d.get("document") else None,
            requester=PublicRef.from_dict(d.get("requester")),
            organisation=PublicRef.from_dict(d.get("organisation")),
            decision_note=d.get("decision_note"),
        )


@dataclass(frozen=True)
class ConsentGrantView:
    id: str
    status: str
    starts_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    request: AccessRequestView | None

    @classmethod
    def from_dict(cls, d: dict) -> ConsentGrantView:
        return cls(
            id=str(d["id"]),
            status=str(d.get("status", "")),
            starts_at=_dt(d["starts_at"]),  # type: ignore[arg-type]
            expires_at=_dt(d["expires_at"]),  # type: ignore[arg-type]
            revoked_at=_dt(d.get("revoked_at")),
            request=AccessRequestView.from_dict(d["request"]) if d.get("request") else None,
        )

    def is_active_now(self, now: datetime) -> bool:
        return self.status == "ACTIVE" and self.revoked_at is None and self.starts_at <= now < self.expires_at


@dataclass(frozen=True)
class DecisionResponse:
    request: AccessRequestView
    grant: ConsentGrantView | None

    @classmethod
    def from_dict(cls, d: dict) -> DecisionResponse:
        return cls(
            request=AccessRequestView.from_dict(d["request"]),
            grant=ConsentGrantView.from_dict(d["grant"]) if d.get("grant") else None,
        )


@dataclass(frozen=True)
class ChallengeCreated:
    challenge_id: str
    token: str
    expires_at: datetime

    @classmethod
    def from_dict(cls, d: dict) -> ChallengeCreated:
        return cls(
            challenge_id=str(d["challenge_id"]),
            token=str(d["token"]),
            expires_at=_dt(d["expires_at"]),  # type: ignore[arg-type]
        )


@dataclass(frozen=True)
class VerifyResponse:
    result: str
    reason: str
    document: DocumentView | None = None
    content_url: str | None = None
    grant_expires_at: datetime | None = None
    checked_at: datetime | None = None
    signature_status: str | None = None  # valid | invalid | unsigned
    signed_by: str | None = None
    signed_at: datetime | None = None
    signature_algorithm: str | None = None

    @classmethod
    def from_dict(cls, d: dict) -> VerifyResponse:
        return cls(
            result=str(d.get("result", "UNKNOWN")),
            reason=str(d.get("reason", "")),
            document=DocumentView.from_dict(d["document"]) if d.get("document") else None,
            content_url=d.get("content_url"),
            grant_expires_at=_dt(d.get("grant_expires_at")),
            checked_at=_dt(d.get("checked_at")),
            signature_status=d.get("signature_status"),
            signed_by=d.get("signed_by"),
            signed_at=_dt(d.get("signed_at")),
            signature_algorithm=d.get("signature_algorithm"),
        )

    @property
    def verified(self) -> bool:
        """Green only when the server answer is exactly VERIFIED (never by default)."""
        return self.result == "VERIFIED"


@dataclass(frozen=True)
class AuditEventView:
    id: str
    occurred_at: datetime
    event_type: str
    outcome: str
    actor: str
    target: str
    reason: str | None = None

    @classmethod
    def from_dict(cls, d: dict) -> AuditEventView:
        return cls(
            id=str(d.get("id", "")),
            occurred_at=_dt(d.get("occurred_at")),  # type: ignore[arg-type]
            event_type=str(d.get("event_type", "")),
            outcome=str(d.get("outcome", "")),
            actor=str(d.get("actor", "")),
            target=str(d.get("target", "")),
            reason=d.get("reason"),
        )


@dataclass(frozen=True)
class ChainReportView:
    """The server recomputed the hash chain over the audit log: intact or broken (see backend/apps/audit/chain.py)."""

    ok: bool
    events: int
    own_events: int
    head: str
    broken_at: int | None = None
    problems: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, d: dict) -> ChainReportView:
        return cls(
            ok=bool(d.get("ok")),
            events=int(d.get("events", 0)),
            own_events=int(d.get("own_events", 0)),
            head=str(d.get("head", "")),
            broken_at=d.get("broken_at"),
            problems=tuple(d.get("problems") or ()),
        )
