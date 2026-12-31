"""Errors and the pure business rules.

`rules.py` functions are pure: input in, answer out. They never touch the
database, the network or the clock (callers pass `now`), so they are trivial to
test with a frozen clock (blueprint §5.3, §10.2).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any

from .enums import Decision, ErrorCode, GrantStatus, ReasonCode, RequestStatus


class RuleError(Exception):
    """A pure rule refused the action. Carries a safe ErrorCode."""

    def __init__(self, code: ErrorCode):
        super().__init__(code)
        self.code = code


@dataclass
class ApiError(Exception):
    """Raised by the ApiClient. `user_message` is always safe to show."""

    code: str
    status: int
    user_message: str

    def __str__(self) -> str:  # pragma: no cover - convenience only
        return f"{self.code} ({self.status})"


# ---------------------------------------------------------------------------
# Decisions (journey step 4)
# ---------------------------------------------------------------------------

DECISION_RESULT = {
    Decision.APPROVE: RequestStatus.APPROVED,
    Decision.DECLINE: RequestStatus.DECLINED,
    Decision.CANCEL: RequestStatus.CANCELLED,
}


def apply_decision(current: str, decision: str) -> str:
    """Map a decision onto the next request status, or raise if not PENDING."""
    if current != RequestStatus.PENDING:
        raise RuleError(ErrorCode.REQUEST_NOT_PENDING)
    return str(DECISION_RESULT[Decision(decision)])


# ---------------------------------------------------------------------------
# Access request validation (journey step 3)
# ---------------------------------------------------------------------------


def request_expiry_is_valid(requested_expiry: datetime, now: datetime) -> bool:
    """The expiry must be in the future and at most MAX_REQUEST_DAYS ahead."""
    if requested_expiry.tzinfo is None or now.tzinfo is None:
        raise ValueError("expiry and now must be timezone-aware")
    max_horizon = now + REQUEST_MAX_HORIZON
    return now < requested_expiry <= max_horizon


REQUEST_MAX_HORIZON = timedelta(days=366)
CHALLENGE_TTL_SECONDS = 300


# ---------------------------------------------------------------------------
# Grant validity (journey step 7) - never trust a status field alone
# ---------------------------------------------------------------------------


def grant_is_currently_valid(
    *, status: str, revoked_at: datetime | None, starts_at: datetime, expires_at: datetime, now: datetime
) -> bool:
    """A grant is valid only when ACTIVE, not revoked, and now is inside its window."""
    if status != GrantStatus.ACTIVE or revoked_at is not None:
        return False
    return starts_at <= now < expires_at


# ---------------------------------------------------------------------------
# Verification (journey step 7) - the most security-critical function.
# Facts are gathered by the server in ONE transaction; this pure function
# decides. Cheap checks first, then permission checks, then integrity.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VerifyFacts:
    challenge_found: bool
    challenge_used: bool
    challenge_expired: bool
    grant_status: str
    grant_revoked: bool
    grant_in_window: bool
    requester_matches: bool
    membership_active: bool
    document_intact: bool | None  # None = not checked yet


@dataclass(frozen=True)
class VerificationDecision:
    result: str  # VerifyResult
    reason: str  # ReasonCode


def decide_verification(facts: VerifyFacts) -> VerificationDecision:
    from .enums import VerifyResult

    def denied(reason: ReasonCode) -> VerificationDecision:
        return VerificationDecision(result=str(VerifyResult.DENIED), reason=str(reason))

    if not facts.challenge_found:
        return denied(ReasonCode.CHALLENGE_NOT_FOUND)
    if facts.challenge_used:
        return denied(ReasonCode.CHALLENGE_ALREADY_USED)
    if facts.challenge_expired:
        return denied(ReasonCode.CHALLENGE_EXPIRED)
    if facts.grant_status != GrantStatus.ACTIVE or facts.grant_revoked:
        return denied(ReasonCode.GRANT_REVOKED)
    if not facts.grant_in_window:
        return denied(ReasonCode.GRANT_EXPIRED)
    if not facts.requester_matches:
        return denied(ReasonCode.WRONG_CLINICIAN)
    if not facts.membership_active:
        return denied(ReasonCode.NO_ACTIVE_MEMBERSHIP)
    if facts.document_intact is not True:  # None (unchecked) or False -> never VERIFIED
        return denied(ReasonCode.INTEGRITY_FAILED)
    return VerificationDecision(result=str(VerifyResult.VERIFIED), reason=str(ReasonCode.GRANT_VALID))


# ---------------------------------------------------------------------------
# Small helpers used by both sides
# ---------------------------------------------------------------------------


def choice_or_none(value: Any, enum_cls: type[StrEnum]) -> StrEnum | None:
    try:
        return enum_cls(value)
    except (ValueError, KeyError):
        return None
