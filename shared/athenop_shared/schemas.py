"""Pydantic schemas: every request and answer of the API.

Used by the Django backend for validation and serialisation. The Flet app does
NOT import this module (it uses `models.py`), so packaged mobile apps stay free
of compiled dependencies. `schemas.py` is the contract; `tests/test_contract.py`
checks that the two never drift apart.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .enums import (
    Decision,
    DocType,
    DocumentSource,
    EventType,
    GrantStatus,
    MembershipRole,
    Outcome,
    Purpose,
    ReasonCode,
    RequestStatus,
    VerifyResult,
)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=512)


class CreateAccessRequest(_Model):
    patient_id: UUID
    document_id: UUID
    purpose: Purpose
    requested_expiry: datetime


class DecisionRequest(_Model):
    decision: Decision
    note: str | None = Field(default=None, max_length=280)


class CreateChallenge(_Model):
    grant_id: UUID


class VerifyRequest(_Model):
    token: str = Field(min_length=16, max_length=512)


# ---------------------------------------------------------------------------
# Public configuration
# ---------------------------------------------------------------------------


class PublicConfig(BaseModel):
    product: str
    version: str
    demo_mode: bool
    demo_accounts: list[str] = Field(default_factory=list)
    challenge_ttl_seconds: int
    demo_banner: str = ""


# ---------------------------------------------------------------------------
# Views (answers)
# ---------------------------------------------------------------------------


class PublicRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str


class MeMembership(BaseModel):
    organisation_id: UUID
    organisation_name: str
    role: MembershipRole
    is_active: bool


class MeView(BaseModel):
    id: UUID
    email: str
    full_name: str
    is_patient: bool
    patient_ref: str | None
    memberships: list[MeMembership]


class PatientDocumentRef(BaseModel):
    """Metadata a clinician needs to choose ONE document to request. Never content or a path."""

    id: UUID
    title: str
    doc_type: DocType
    source: DocumentSource


class PatientSummary(BaseModel):
    id: UUID
    patient_ref: str
    display_name: str
    clinic_patient_ref: str | None = None
    documents: list[PatientDocumentRef] = Field(default_factory=list)


class DocumentView(BaseModel):
    id: UUID
    title: str
    doc_type: DocType
    source: DocumentSource
    sha256: str
    size_bytes: int
    issued_on: str | None = None
    issuer: PublicRef | None
    issuer_organisation: PublicRef | None
    created_at: datetime
    signature_status: str | None = None  # valid | invalid | unsigned (stored before signatures existed)


class AccessRequestView(BaseModel):
    id: UUID
    status: RequestStatus
    purpose: Purpose
    requested_expiry: datetime
    created_at: datetime
    decided_at: datetime | None
    patient: PatientSummary
    document: DocumentView
    requester: PublicRef
    organisation: PublicRef
    decision_note: str | None = None


class ConsentGrantView(BaseModel):
    id: UUID
    status: GrantStatus
    starts_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    request: AccessRequestView


class DecisionResponse(BaseModel):
    request: AccessRequestView
    grant: ConsentGrantView | None


class ChallengeCreated(BaseModel):
    challenge_id: UUID
    token: str
    expires_at: datetime


class VerifyResponse(BaseModel):
    result: VerifyResult
    reason: ReasonCode
    document: DocumentView | None = None
    content_url: str | None = None
    grant_expires_at: datetime | None = None
    checked_at: datetime
    signature_status: str | None = None  # valid | invalid | unsigned (stored before signatures existed)
    signed_by: str | None = None  # the clinic, or "AthenOp" for a patient's own upload
    signed_at: datetime | None = None
    signature_algorithm: str | None = None


class AuditEventView(BaseModel):
    id: UUID
    occurred_at: datetime
    event_type: EventType
    outcome: Outcome
    actor: str
    target: str
    reason: ReasonCode | None = None


class ChainReportView(BaseModel):
    """Result of recomputing the hash chain over the audit log (see backend/apps/audit/chain.py)."""

    ok: bool
    events: int
    own_events: int
    first_at: datetime | None = None
    last_at: datetime | None = None
    head: str
    broken_at: int | None = None
    problems: list[str] = []


class ErrorBody(BaseModel):
    error: str
    message: str
