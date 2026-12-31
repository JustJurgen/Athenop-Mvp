"""Sign-in with throttling. One place decides whether a login may proceed."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from math import ceil

from apps.audit.services import record
from apps.website.exceptions import ApiError
from athenop_shared.enums import ErrorCode, EventType, Outcome
from django.conf import settings
from django.contrib.auth import authenticate
from django.utils import timezone
from knox.models import AuthToken

from .models import LoginAttempt, User

THROTTLED_MESSAGE = "Too many sign-in attempts. Try again later."


@dataclass(frozen=True)
class LoginResult:
    user: User
    token: str
    expiry: str  # ISO 8601


def _failures_in_window(*, email: str | None, ip: str | None, window_start):
    """Failed sign-ins inside the window, filtered by account and/or by address."""
    qs = LoginAttempt.objects.filter(succeeded=False, at__gte=window_start)
    if email is not None:
        qs = qs.filter(email=email)
    if ip is not None:
        qs = qs.filter(client_ip=ip)
    return qs


def _retry_after(failures, window_seconds: int) -> int:
    """Seconds until the oldest counted failure leaves the window, rounded up."""
    oldest = failures.order_by("at").values_list("at", flat=True).first()
    if oldest is None:
        return window_seconds
    remaining = (oldest + timedelta(seconds=window_seconds) - timezone.now()).total_seconds()
    return max(1, ceil(remaining))


def prune_login_attempts(days: int = 30) -> int:
    """Operational data is short-lived. Called by a periodic job (management command `prune`)."""
    cutoff = timezone.now() - timedelta(days=days)
    return LoginAttempt.objects.filter(at__lt=cutoff).delete()[0]


def authenticate_login(*, email: str, password: str, client_ip: str | None) -> LoginResult:
    """Check the throttle, verify the password (Argon2) and issue an expiring knox token.

    The answer for an unknown account, a wrong password and an inactive account is
    identical, so the endpoint never reveals which accounts exist.

    A request that the throttle refuses is not recorded as a failure. If it were, every
    retry would move the window forward and a locked account could never unlock: it opens
    again `LOGIN_WINDOW_SECONDS` after the last attempt that actually checked a password.
    """
    email = email.strip().lower()
    now = timezone.now()
    window = settings.LOGIN_WINDOW_SECONDS
    window_start = now - timedelta(seconds=window)
    generic = ApiError(
        ErrorCode.UNAUTHENTICATED, message="Email or password is not correct, or the account is inactive."
    )

    # 1. Per-account lock (primary: the server sees the Flet server's IP for every app user).
    account_failures = _failures_in_window(email=email, ip=None, window_start=window_start)
    if account_failures.count() >= settings.LOGIN_MAX_FAILURES_PER_ACCOUNT:
        raise ApiError(
            ErrorCode.TOO_MANY_REQUESTS,
            message=THROTTLED_MESSAGE,
            headers={"Retry-After": str(_retry_after(account_failures, window))},
        )
    # 2. Per-IP ceiling (backstop against trying many accounts from one place).
    if client_ip:
        ip_failures = _failures_in_window(email=None, ip=client_ip, window_start=window_start)
        if ip_failures.count() >= settings.LOGIN_MAX_FAILURES_PER_IP:
            raise ApiError(
                ErrorCode.TOO_MANY_REQUESTS,
                message=THROTTLED_MESSAGE,
                headers={"Retry-After": str(_retry_after(ip_failures, window))},
            )

    # 3. Verify. ModelBackend runs the hasher once even for unknown accounts (timing).
    user = authenticate(request=None, username=email, password=password)
    if user is None or not user.is_active:
        _attempt(email, client_ip, False)
        record(
            EventType.LOGIN_FAILED,
            actor=None,
            outcome=Outcome.DENIED,
            client_ip=client_ip,
            detail="Sign-in refused",
            occurred_at=now,
        )
        raise generic

    _attempt(email, client_ip, True)
    record(
        EventType.LOGIN_SUCCEEDED,
        actor=user,
        outcome=Outcome.SUCCESS,
        client_ip=client_ip,
        detail="Signed in",
        occurred_at=now,
    )
    instance, token = AuthToken.objects.create(user=user, expiry=settings.REST_KNOX["TOKEN_TTL"])
    return LoginResult(user=user, token=token, expiry=instance.expiry.isoformat())


def _attempt(email: str, client_ip: str | None, succeeded: bool) -> None:
    LoginAttempt.objects.create(email=email[:254], client_ip=client_ip, succeeded=succeeded)


def revoke_token(request) -> None:
    """Logout: delete the knox token row. The client forgets the token itself."""
    auth = getattr(request, "auth", None)
    if auth is not None and hasattr(auth, "delete"):
        auth.delete()
