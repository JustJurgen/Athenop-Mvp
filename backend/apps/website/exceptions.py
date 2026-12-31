"""One error contract for the whole API: {"error": CODE, "message": safe text}.

Every refusal is also an ApiError inside services/policies, so the view layer
stays thin. Pydantic validation failures become 400 VALIDATION_ERROR without
echoing the invalid input back.
"""

from __future__ import annotations

from typing import Any

from athenop_shared.enums import ERROR_MESSAGES, ErrorCode
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from pydantic import ValidationError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import set_rollback


class ApiError(Exception):
    """Raise from a policy or service. `code` selects the safe, non-revealing message."""

    def __init__(
        self,
        code: ErrorCode | str,
        http_status: int | None = None,
        message: str | None = None,
        headers: dict | None = None,
    ):
        super().__init__(str(code))
        self.code = str(code)
        self.http_status = http_status or _default_status(self.code)
        self.message = message or ERROR_MESSAGES.get(self.code, ERROR_MESSAGES[str(ErrorCode.UNKNOWN)])
        self.headers = headers or {}


_STATUS = {
    str(ErrorCode.VALIDATION_ERROR): status.HTTP_400_BAD_REQUEST,
    str(ErrorCode.UNAUTHENTICATED): status.HTTP_401_UNAUTHORIZED,
    str(ErrorCode.FORBIDDEN): status.HTTP_403_FORBIDDEN,
    str(ErrorCode.NOT_FOUND): status.HTTP_404_NOT_FOUND,
    str(ErrorCode.REQUEST_NOT_PENDING): status.HTTP_409_CONFLICT,
    str(ErrorCode.REQUEST_DENIED): status.HTTP_403_FORBIDDEN,
    str(ErrorCode.GRANT_NOT_ACTIVE): status.HTTP_409_CONFLICT,
    str(ErrorCode.CHALLENGE_DENIED): status.HTTP_403_FORBIDDEN,
    str(ErrorCode.TOO_MANY_REQUESTS): status.HTTP_429_TOO_MANY_REQUESTS,
    str(ErrorCode.UNAVAILABLE): status.HTTP_503_SERVICE_UNAVAILABLE,
    str(ErrorCode.UNKNOWN): status.HTTP_500_INTERNAL_SERVER_ERROR,
}


def _default_status(code: str) -> int:
    return _STATUS.get(code, status.HTTP_400_BAD_REQUEST)


def error_body(code: str, message: str | None = None) -> dict[str, Any]:
    return {"error": code, "message": message or ERROR_MESSAGES.get(code, ERROR_MESSAGES[str(ErrorCode.UNKNOWN)])}


def exception_handler(exc: Exception, context: dict) -> Response | None:
    """DRF hook: map every exception onto the contract. Never leak internals."""
    request = context.get("request")
    if isinstance(exc, ApiError):
        set_rollback()
        body = error_body(exc.code, exc.message)
        return Response(body, status=exc.http_status, headers=exc.headers or None)

    if isinstance(exc, ValidationError):
        set_rollback()
        # Only the field names, never the offending values.
        fields = sorted({str(err["loc"][-1]) for err in exc.errors() if err.get("loc")})
        return Response(
            error_body(str(ErrorCode.VALIDATION_ERROR), "Invalid input: " + ", ".join(fields) + "."),
            status=status.HTTP_400_BAD_REQUEST,
        )

    if isinstance(exc, DjangoPermissionDenied):
        set_rollback()
        return Response(error_body(str(ErrorCode.FORBIDDEN)), status=status.HTTP_403_FORBIDDEN)

    from rest_framework.exceptions import APIException
    from rest_framework.views import exception_handler as drf_handler

    response = drf_handler(exc, context)
    if response is not None:
        set_rollback()
        data = response.data
        code = str(ErrorCode.UNKNOWN)
        if response.status_code == status.HTTP_401_UNAUTHORIZED:
            code = str(ErrorCode.UNAUTHENTICATED)
        elif response.status_code == status.HTTP_403_FORBIDDEN:
            code = str(ErrorCode.FORBIDDEN)
        elif response.status_code == status.HTTP_404_NOT_FOUND:
            code = str(ErrorCode.NOT_FOUND)
        elif response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            code = str(ErrorCode.TOO_MANY_REQUESTS)
        elif response.status_code == status.HTTP_400_BAD_REQUEST:
            code = str(ErrorCode.VALIDATION_ERROR)
        detail = data.get("detail") if isinstance(data, dict) else None
        message = str(detail) if detail and code == str(ErrorCode.VALIDATION_ERROR) else None
        return Response(
            error_body(code, message), status=response.status_code, headers=getattr(response, "headers", None)
        )

    if isinstance(exc, APIException):
        set_rollback()
        return Response(error_body(str(ErrorCode.UNKNOWN)), status=exc.status_code)

    # Unexpected error: log the type and traceback (never the request body), return a generic body.
    import logging

    logging.getLogger("apps").exception("Unhandled %s in %s", type(exc).__name__, request.path if request else "?")
    set_rollback()
    return Response(error_body(str(ErrorCode.UNKNOWN)), status=status.HTTP_500_INTERNAL_SERVER_ERROR)
