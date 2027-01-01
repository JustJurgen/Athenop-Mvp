"""Enums shared by the Django backend, the Flet app and the tests.

Every value is a plain string on the wire. The backend and the app must never
define these values twice, so they live here (blueprint §5.3).
"""

from enum import StrEnum


class RequestStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    DECLINED = "DECLINED"
    CANCELLED = "CANCELLED"


class Decision(StrEnum):
    APPROVE = "APPROVE"
    DECLINE = "DECLINE"
    CANCEL = "CANCEL"


class Purpose(StrEnum):
    """Why a clinician asks to see one document. Final list: ADR-0002/0004."""

    TREATMENT = "TREATMENT"
    CARE_COORDINATION = "CARE_COORDINATION"
    PATIENT_REQUEST = "PATIENT_REQUEST"


class GrantStatus(StrEnum):
    ACTIVE = "ACTIVE"
    REVOKED = "REVOKED"


class DocumentSource(StrEnum):
    PATIENT_UPLOADED = "PATIENT_UPLOADED"
    PROVIDER_ISSUED = "PROVIDER_ISSUED"


class DocType(StrEnum):
    MEDICATION_LIST = "MEDICATION_LIST"
    VACCINATION_RECORD = "VACCINATION_RECORD"
    ALLERGY_STATEMENT = "ALLERGY_STATEMENT"
    DISCHARGE_SUMMARY = "DISCHARGE_SUMMARY"
    OTHER = "OTHER"


class MembershipRole(StrEnum):
    CLINICIAN = "CLINICIAN"
    CLINIC_ADMIN = "CLINIC_ADMIN"


class OrganisationStatus(StrEnum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"


class LinkStatus(StrEnum):
    ACTIVE = "ACTIVE"
    ENDED = "ENDED"


class Outcome(StrEnum):
    SUCCESS = "SUCCESS"
    DENIED = "DENIED"
    UNKNOWN = "UNKNOWN"


class VerifyResult(StrEnum):
    VERIFIED = "VERIFIED"
    DENIED = "DENIED"
    UNKNOWN = "UNKNOWN"


class ReasonCode(StrEnum):
    """Exact reason of a verification. Audit log only; screens show plain words."""

    GRANT_VALID = "GRANT_VALID"
    CHALLENGE_NOT_FOUND = "CHALLENGE_NOT_FOUND"
    CHALLENGE_ALREADY_USED = "CHALLENGE_ALREADY_USED"
    CHALLENGE_EXPIRED = "CHALLENGE_EXPIRED"
    GRANT_REVOKED = "GRANT_REVOKED"
    GRANT_EXPIRED = "GRANT_EXPIRED"
    WRONG_CLINICIAN = "WRONG_CLINICIAN"
    NO_ACTIVE_MEMBERSHIP = "NO_ACTIVE_MEMBERSHIP"
    INTEGRITY_FAILED = "INTEGRITY_FAILED"
    SIGNATURE_INVALID = "SIGNATURE_INVALID"
    REQUEST_REFUSED = "REQUEST_REFUSED"
    NO_VALID_GRANT = "NO_VALID_GRANT"
    GRANT_NOT_ACTIVE = "GRANT_NOT_ACTIVE"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"


class EventType(StrEnum):
    ACCESS_REQUESTED = "ACCESS_REQUESTED"
    ACCESS_APPROVED = "ACCESS_APPROVED"
    ACCESS_DECLINED = "ACCESS_DECLINED"
    ACCESS_CANCELLED = "ACCESS_CANCELLED"
    CHALLENGE_CREATED = "CHALLENGE_CREATED"
    VERIFICATION_VERIFIED = "VERIFICATION_VERIFIED"
    VERIFICATION_DENIED = "VERIFICATION_DENIED"
    DOCUMENT_UPLOADED = "DOCUMENT_UPLOADED"
    DOCUMENT_CONTENT_READ = "DOCUMENT_CONTENT_READ"
    CONSENT_REVOKED = "CONSENT_REVOKED"
    LOGIN_SUCCEEDED = "LOGIN_SUCCEEDED"
    LOGIN_FAILED = "LOGIN_FAILED"
    DEMO_RESET = "DEMO_RESET"


class ErrorCode(StrEnum):
    """Machine-readable error codes. The app maps these to safe user messages."""

    VALIDATION_ERROR = "VALIDATION_ERROR"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    REQUEST_NOT_PENDING = "REQUEST_NOT_PENDING"
    REQUEST_DENIED = "REQUEST_DENIED"
    GRANT_NOT_ACTIVE = "GRANT_NOT_ACTIVE"
    CHALLENGE_DENIED = "CHALLENGE_DENIED"
    DOCUMENT_INTEGRITY_FAILED = "DOCUMENT_INTEGRITY_FAILED"
    UNSUPPORTED_FILE = "UNSUPPORTED_FILE"
    TOO_MANY_REQUESTS = "TOO_MANY_REQUESTS"
    UNAVAILABLE = "UNAVAILABLE"
    UNKNOWN = "UNKNOWN"


# Plain, non-revealing messages. They never say whether another record exists.
REASON_MESSAGES: dict[str, str] = {
    ReasonCode.GRANT_VALID: "Permission is valid.",
    ReasonCode.CHALLENGE_NOT_FOUND: "This code is not recognised. Ask the patient for a new code.",
    ReasonCode.CHALLENGE_ALREADY_USED: "This code was already used once. Each code works exactly once.",
    ReasonCode.CHALLENGE_EXPIRED: "This code has expired. Ask the patient to show a new code.",
    ReasonCode.GRANT_REVOKED: "The patient has withdrawn this permission.",
    ReasonCode.GRANT_EXPIRED: "This permission has expired.",
    ReasonCode.WRONG_CLINICIAN: "This permission was given to a different clinician.",
    ReasonCode.NO_ACTIVE_MEMBERSHIP: "You no longer have an active role in this clinic.",
    ReasonCode.INTEGRITY_FAILED: "The document no longer matches its checksum. Nothing is shown.",
    ReasonCode.SIGNATURE_INVALID: "The document's signature does not verify. Nothing is shown.",
    ReasonCode.REQUEST_REFUSED: "The request was refused: the clinic, the patient link or the document did not allow it.",  # noqa: E501
    ReasonCode.NO_VALID_GRANT: "No valid permission covers this document. Nothing is shown.",
    ReasonCode.GRANT_NOT_ACTIVE: "This permission is no longer active.",
    ReasonCode.SERVICE_UNAVAILABLE: "The service could not complete the check. Please try again.",
}

ERROR_MESSAGES: dict[str, str] = {
    ErrorCode.VALIDATION_ERROR: "Some details are missing or invalid. Please check and try again.",
    ErrorCode.UNAUTHENTICATED: "Please sign in to continue.",
    ErrorCode.FORBIDDEN: "You are not allowed to do this.",
    ErrorCode.NOT_FOUND: "We could not find that item.",
    ErrorCode.REQUEST_NOT_PENDING: "This request was already decided.",
    ErrorCode.REQUEST_DENIED: "This request cannot be created.",
    ErrorCode.GRANT_NOT_ACTIVE: "This permission is no longer active.",
    ErrorCode.CHALLENGE_DENIED: "The check could not be completed.",
    ErrorCode.DOCUMENT_INTEGRITY_FAILED: "The document no longer matches its checksum. Nothing is shown.",
    ErrorCode.UNSUPPORTED_FILE: "This file type or size is not supported.",
    ErrorCode.TOO_MANY_REQUESTS: "Too many attempts. Please wait a moment and try again.",
    ErrorCode.UNAVAILABLE: "The service is unavailable right now. Please try again later.",
    ErrorCode.UNKNOWN: "Something went wrong. Please try again.",
}

EVENT_LABELS: dict[str, str] = {
    EventType.ACCESS_REQUESTED: "Access requested",
    EventType.ACCESS_APPROVED: "Access approved",
    EventType.ACCESS_DECLINED: "Access declined",
    EventType.ACCESS_CANCELLED: "Request cancelled",
    EventType.CHALLENGE_CREATED: "Verification code created",
    EventType.VERIFICATION_VERIFIED: "Verification passed",
    EventType.VERIFICATION_DENIED: "Verification denied",
    EventType.DOCUMENT_UPLOADED: "Document uploaded",
    EventType.DOCUMENT_CONTENT_READ: "Document opened",
    EventType.CONSENT_REVOKED: "Permission revoked",
    EventType.LOGIN_SUCCEEDED: "Signed in",
    EventType.LOGIN_FAILED: "Sign-in refused",
    EventType.DEMO_RESET: "Demo data reset",
}
