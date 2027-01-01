"""QR challenges: create (patient) and verify (clinician).

`verify_challenge` is the most security-critical function of the MVP. Everything
happens in ONE transaction with the challenge row locked; the pure rule
`decide_verification` makes the decision; the challenge is consumed only on
VERIFIED; and every outcome - including a service failure - is audited.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

from apps.audit.services import record
from apps.consent.policies import may_act_as_clinician
from apps.documents.signing import signature_status
from apps.website.exceptions import ApiError
from athenop_shared.enums import ErrorCode, EventType, Outcome, ReasonCode, VerifyResult
from athenop_shared.rules import VerificationDecision, VerifyFacts, decide_verification, grant_is_currently_valid
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import status

from .models import VerificationChallenge, generate_token, hash_token


def create_challenge(*, actor, grant, client_ip=None):
    """Journey step 6. Only the patient who owns an ACTIVE, unexpired grant may create one.

    A refusal is audited in its own committed transaction so the event survives the failing request.
    """
    from apps.consent.models import ConsentGrant

    now = timezone.now()
    with transaction.atomic():
        locked = (
            ConsentGrant.objects.select_for_update()
            .select_related("request__document", "request__patient", "request__organisation")
            .get(pk=grant.pk)
        )
        valid = grant_is_currently_valid(
            status=locked.status,
            revoked_at=locked.revoked_at,
            starts_at=locked.starts_at,
            expires_at=locked.expires_at,
            now=now,
        )
        if not valid:
            record(
                EventType.CHALLENGE_CREATED,
                actor=actor,
                patient=locked.request.patient,
                organisation=locked.request.organisation,
                target=locked.request.document,
                outcome=Outcome.DENIED,
                reason=ReasonCode.GRANT_NOT_ACTIVE,
                client_ip=client_ip,
                occurred_at=now,
            )
    if not valid:
        raise ApiError(ErrorCode.GRANT_NOT_ACTIVE, status.HTTP_409_CONFLICT)

    with transaction.atomic():
        raw_token = generate_token()
        challenge = VerificationChallenge.objects.create(
            grant=locked,
            token_hash=hash_token(raw_token),
            expires_at=now + timedelta(seconds=settings.CHALLENGE_TTL_SECONDS),
        )
        record(
            EventType.CHALLENGE_CREATED,
            actor=actor,
            patient=locked.request.patient,
            organisation=locked.request.organisation,
            target=locked.request.document,
            client_ip=client_ip,
            occurred_at=now,
            detail=f"Challenge {challenge.id} valid {settings.CHALLENGE_TTL_SECONDS}s",
        )
    return challenge, raw_token


def _audit(clinician, *, req, outcome, reason, client_ip, now, detail):
    record(
        EventType.VERIFICATION_VERIFIED if outcome is Outcome.SUCCESS else EventType.VERIFICATION_DENIED,
        actor=clinician,
        patient=req.patient if req else None,
        organisation=req.organisation if req else None,
        target=req.document if req else None,
        outcome=outcome,
        reason=reason,
        client_ip=client_ip,
        occurred_at=now,
        detail=detail,
    )


@transaction.atomic
def verify_challenge(*, clinician, raw_token: str, client_ip=None):
    """Journey step 7. Returns (VerificationDecision, grant|None, challenge|None).

    Order: cheap challenge checks, then permission checks, then (only if all of
    those pass) the expensive integrity check. Raises ApiError(UNAVAILABLE) when
    something unexpected happens; the view turns that into 503 UNKNOWN.
    """
    now = timezone.now()
    challenge = (
        VerificationChallenge.objects.select_for_update()
        .select_related(
            "grant__request__document__patient",
            "grant__request__patient",
            "grant__request__organisation",
            "grant__request__requester",
        )
        .filter(token_hash=hash_token(raw_token))
        .first()
    )
    if challenge is None:
        _audit(
            clinician,
            req=None,
            outcome=Outcome.DENIED,
            reason=ReasonCode.CHALLENGE_NOT_FOUND,
            client_ip=client_ip,
            now=now,
            detail="QR check",
        )
        return (
            decide_verification(VerifyFacts(False, False, False, "ACTIVE", False, False, False, False, None)),
            None,
            None,
        )

    grant = challenge.grant
    req = grant.request
    facts = VerifyFacts(
        challenge_found=True,
        challenge_used=challenge.used_at is not None,
        challenge_expired=challenge.expires_at <= now,
        grant_status=grant.status,
        grant_revoked=grant.revoked_at is not None,
        grant_in_window=grant_is_currently_valid(
            status=grant.status,
            revoked_at=grant.revoked_at,
            starts_at=grant.starts_at,
            expires_at=grant.expires_at,
            now=now,
        ),
        requester_matches=req.requester_id == clinician.id,
        membership_active=may_act_as_clinician(clinician, req.organisation_id),
        document_intact=True,  # placeholder: evaluated only after every cheap check passes
    )
    decision = decide_verification(facts)
    if decision.result == VerifyResult.VERIFIED.value:
        if not req.document.verify_integrity():
            decision = decide_verification(replace(facts, document_intact=False))
        elif signature_status(req.document) == "invalid":
            decision = VerificationDecision(result=VerifyResult.DENIED.value, reason=ReasonCode.SIGNATURE_INVALID)
        else:
            challenge.used_at = now  # consume the QR: only on VERIFIED
            challenge.save(update_fields=["used_at"])
            _audit(
                clinician,
                req=req,
                outcome=Outcome.SUCCESS,
                reason=decision.reason,
                client_ip=client_ip,
                now=now,
                detail=f"Challenge {challenge.id} verified",
            )
            return decision, grant, challenge
    _audit(
        clinician,
        req=req,
        outcome=Outcome.DENIED,
        reason=decision.reason,
        client_ip=client_ip,
        now=now,
        detail="QR check",
    )
    return decision, grant, challenge


def verify_or_unknown(*, clinician, raw_token: str, client_ip=None):
    """Wrapper for the view: unexpected errors become UNKNOWN (503), never VERIFIED, and are audited."""
    try:
        return verify_challenge(clinician=clinician, raw_token=raw_token, client_ip=client_ip)
    except ApiError:
        raise
    except Exception:
        try:
            record(
                EventType.VERIFICATION_DENIED,
                actor=clinician,
                outcome=Outcome.UNKNOWN,
                reason=ReasonCode.SERVICE_UNAVAILABLE,
                client_ip=client_ip,
                detail="Service could not decide",
            )
        except Exception:
            pass
        raise ApiError(ErrorCode.UNAVAILABLE, status.HTTP_503_SERVICE_UNAVAILABLE) from None
