"""Pure rules: apply_decision, expiry, grant window, and every verification reason."""

from datetime import datetime, timedelta, timezone

import pytest
from athenop_shared.enums import Decision, ErrorCode, ReasonCode, RequestStatus, VerifyResult
from athenop_shared.rules import (
    ApiError,
    RuleError,
    VerifyFacts,
    apply_decision,
    decide_verification,
    grant_is_currently_valid,
    request_expiry_is_valid,
)

NOW = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)


def facts(**overrides):
    base = dict(
        challenge_found=True,
        challenge_used=False,
        challenge_expired=False,
        grant_status="ACTIVE",
        grant_revoked=False,
        grant_in_window=True,
        requester_matches=True,
        membership_active=True,
        document_intact=True,
    )
    base.update(overrides)
    return VerifyFacts(**base)


def test_apply_decision_approve_decline_cancel():
    assert apply_decision("PENDING", Decision.APPROVE) == RequestStatus.APPROVED
    assert apply_decision("PENDING", Decision.DECLINE) == RequestStatus.DECLINED
    assert apply_decision("PENDING", Decision.CANCEL) == RequestStatus.CANCELLED


def test_apply_decision_on_decided_request_raises():
    with pytest.raises(RuleError) as exc:
        apply_decision("APPROVED", Decision.DECLINE)
    assert exc.value.code == ErrorCode.REQUEST_NOT_PENDING


@pytest.mark.parametrize(
    "expiry,ok",
    [
        (NOW + timedelta(days=1), True),
        (NOW, False),
        (NOW - timedelta(days=1), False),
        (NOW + timedelta(days=400), False),
    ],
)
def test_request_expiry(expiry, ok):
    assert request_expiry_is_valid(expiry, NOW) is ok


def test_request_expiry_requires_aware_datetimes():
    with pytest.raises(ValueError):
        request_expiry_is_valid(datetime(2027, 1, 1), NOW)


def test_grant_valid_only_inside_window_and_not_revoked():
    kw = dict(status="ACTIVE", revoked_at=None, starts_at=NOW - timedelta(hours=1), expires_at=NOW + timedelta(hours=1))
    assert grant_is_currently_valid(now=NOW, **kw)
    assert not grant_is_currently_valid(now=NOW + timedelta(hours=1), **kw)  # T20: expiry even if status still ACTIVE
    assert not grant_is_currently_valid(now=NOW, **{**kw, "status": "REVOKED"})
    assert not grant_is_currently_valid(now=NOW, **{**kw, "revoked_at": NOW})


@pytest.mark.parametrize(
    "overrides,reason",
    [
        (dict(challenge_found=False), ReasonCode.CHALLENGE_NOT_FOUND),
        (dict(challenge_used=True), ReasonCode.CHALLENGE_ALREADY_USED),
        (dict(challenge_expired=True), ReasonCode.CHALLENGE_EXPIRED),
        (dict(grant_status="REVOKED"), ReasonCode.GRANT_REVOKED),
        (dict(grant_revoked=True), ReasonCode.GRANT_REVOKED),
        (dict(grant_in_window=False), ReasonCode.GRANT_EXPIRED),
        (dict(requester_matches=False), ReasonCode.WRONG_CLINICIAN),
        (dict(membership_active=False), ReasonCode.NO_ACTIVE_MEMBERSHIP),
        (dict(document_intact=False), ReasonCode.INTEGRITY_FAILED),
        (dict(document_intact=None), ReasonCode.INTEGRITY_FAILED),  # unchecked is never VERIFIED
    ],
)
def test_decide_verification_denies_each_reason(overrides, reason):
    decision = decide_verification(facts(**overrides))
    assert (decision.result, decision.reason) == (VerifyResult.DENIED, reason)


def test_decide_verification_verified_only_when_everything_holds():
    decision = decide_verification(facts())
    assert (decision.result, decision.reason) == (VerifyResult.VERIFIED, ReasonCode.GRANT_VALID)


def test_cheap_checks_come_before_permission_and_integrity():
    """Multiple failures at once: the cheapest (challenge) reason wins."""
    decision = decide_verification(facts(challenge_used=True, requester_matches=False, document_intact=False))
    assert decision.reason == ReasonCode.CHALLENGE_ALREADY_USED
    decision = decide_verification(facts(requester_matches=False, document_intact=False))
    assert decision.reason == ReasonCode.WRONG_CLINICIAN


def test_api_error_is_safe_to_show():
    err = ApiError(
        code="UNAVAILABLE", status=503, user_message="The service is unavailable right now. Please try again later."
    )
    assert "token" not in err.user_message
