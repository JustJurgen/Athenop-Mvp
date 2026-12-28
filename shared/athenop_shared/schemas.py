from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from .enums import Decision, GrantStatus, Purpose, RequestStatus


class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    token: str
    expires_at: datetime | None = None


class PatientSummary(BaseModel):
    id: int
    display_name: str


class CreateAccessRequest(BaseModel):
    patient_id: int
    document_id: int
    purpose: Purpose
    requested_expiry: datetime


class AccessRequestView(BaseModel):
    id: int
    patient_id: int
    document_id: int
    clinician_id: int
    organisation_id: int
    purpose: Purpose
    requested_expiry: datetime
    status: RequestStatus
    created_at: datetime


class DecisionRequest(BaseModel):
    decision: Decision


class ConsentGrantView(BaseModel):
    id: int
    request_id: int
    patient_id: int
    clinician_id: int
    document_id: int
    organisation_id: int
    purpose: Purpose
    starts_at: datetime
    expires_at: datetime
    status: GrantStatus
    approved_by: int


class ChallengeCreated(BaseModel):
    token: str
    expires_at: datetime


class VerifyRequest(BaseModel):
    token: str


class VerifyResult(BaseModel):
    result: Literal["VERIFIED", "DENIED", "UNKNOWN"]
    reason_code: str | None = None
    document_id: int | None = None
    patient_id: int | None = None
    purpose: Purpose | None = None
