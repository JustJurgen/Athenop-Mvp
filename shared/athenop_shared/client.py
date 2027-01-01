"""ApiClient: one async method per endpoint.

The client holds the token in memory only (one client per app session). It
never makes business decisions: it sends, parses into `models.py` types and
raises `ApiError` with a safe `user_message`. A network failure raises
`UNAVAILABLE`, which the screens show as UNKNOWN - never as VERIFIED.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from . import routes
from .enums import ERROR_MESSAGES, ErrorCode, RequestStatus
from .models import (
    AccessRequestView,
    AuditEventView,
    ChainReportView,
    ChallengeCreated,
    ConsentGrantView,
    DecisionResponse,
    DocumentView,
    MeView,
    PatientSummary,
    PublicConfig,
    VerifyResponse,
)
from .rules import ApiError

DEFAULT_TIMEOUT = 10.0


def _error_from_status(status: int, body: Any) -> ApiError:
    code = str(body.get("error")) if isinstance(body, dict) and body.get("error") else ""
    message = str(body.get("message")) if isinstance(body, dict) and body.get("message") else ""
    if status == 401:
        code = code or str(ErrorCode.UNAUTHENTICATED)
    elif status == 403:
        code = code or str(ErrorCode.FORBIDDEN)
    elif status == 404:
        code = code or str(ErrorCode.NOT_FOUND)
    elif status == 429:
        code = code or str(ErrorCode.TOO_MANY_REQUESTS)
    elif status >= 500:
        code = code or str(ErrorCode.UNAVAILABLE)
    else:
        code = code or str(ErrorCode.UNKNOWN)
    return ApiError(
        code=code,
        status=status,
        user_message=message or ERROR_MESSAGES.get(code, ERROR_MESSAGES[str(ErrorCode.UNKNOWN)]),
    )


class ApiClient:
    def __init__(self, base_url: str, timeout: float = DEFAULT_TIMEOUT):
        self._http = httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=timeout)
        self._token: str | None = None

    # -- session ----------------------------------------------------------

    @property
    def is_signed_in(self) -> bool:
        return self._token is not None

    def set_token(self, token: str) -> None:
        self._token = token
        self._http.headers["Authorization"] = f"Token {token}"

    def clear_token(self) -> None:
        self._token = None
        self._http.headers.pop("Authorization", None)

    async def aclose(self) -> None:
        await self._http.aclose()

    # -- transport ----------------------------------------------------------

    async def _send(self, method: str, url: str, *, as_json: bool = True, **kwargs: Any) -> Any:
        headers = kwargs.pop("headers", {})
        try:
            response = await self._http.request(method, url, headers=headers, **kwargs)
        except httpx.TimeoutException:
            raise ApiError(str(ErrorCode.UNAVAILABLE), 503, ERROR_MESSAGES[str(ErrorCode.UNAVAILABLE)]) from None
        except httpx.HTTPError:
            raise ApiError(str(ErrorCode.UNAVAILABLE), 503, ERROR_MESSAGES[str(ErrorCode.UNAVAILABLE)]) from None

        if response.status_code >= 400:
            try:
                body = response.json()
            except (ValueError, json.JSONDecodeError):
                body = None
            raise _error_from_status(response.status_code, body)
        if not as_json or not response.content:
            return None
        try:
            return response.json()
        except (ValueError, json.JSONDecodeError) as exc:
            raise ApiError(
                str(ErrorCode.UNKNOWN), response.status_code, ERROR_MESSAGES[str(ErrorCode.UNKNOWN)]
            ) from exc

    # -- public -------------------------------------------------------------

    async def health(self) -> dict:
        return await self._send("GET", routes.HEALTH)

    async def config(self) -> PublicConfig:
        return PublicConfig.from_dict(await self._send("GET", routes.CONFIG))

    # -- auth ---------------------------------------------------------------

    async def login(self, email: str, password: str) -> MeView:
        data = await self._send("POST", routes.LOGIN, json={"email": email, "password": password})
        self.set_token(str(data["token"]))
        return await self.me()

    async def logout(self) -> None:
        try:
            if self._token:
                await self._send("POST", routes.LOGOUT, as_json=False)
        finally:
            self.clear_token()

    async def me(self) -> MeView:
        return MeView.from_dict(await self._send("GET", routes.ME))

    # -- patients -------------------------------------------------------------

    async def list_patients(self) -> list[PatientSummary]:
        return [PatientSummary.from_dict(p) for p in await self._send("GET", routes.PATIENTS)]

    async def get_patient(self, patient_id: str) -> PatientSummary:
        return PatientSummary.from_dict(await self._send("GET", routes.PATIENT.format(id=patient_id)))

    # -- documents ------------------------------------------------------------

    async def list_documents(self) -> list[DocumentView]:
        return [DocumentView.from_dict(d) for d in await self._send("GET", routes.DOCUMENTS)]

    async def get_document(self, document_id: str) -> DocumentView:
        return DocumentView.from_dict(await self._send("GET", routes.DOCUMENT.format(id=document_id)))

    async def download_document(self, content_url: str) -> tuple[bytes, dict]:
        """Fetch file bytes. Re-checks nothing itself: the server decides (blueprint step 8)."""
        headers = dict(self._http.headers)
        async with httpx.AsyncClient(base_url=self._http.base_url, timeout=DEFAULT_TIMEOUT) as client:
            try:
                response = await client.get(content_url, headers=headers)
            except httpx.HTTPError as exc:
                raise ApiError(str(ErrorCode.UNAVAILABLE), 503, ERROR_MESSAGES[str(ErrorCode.UNAVAILABLE)]) from exc
        if response.status_code >= 400:
            try:
                body = response.json()
            except ValueError:
                body = None
            raise _error_from_status(response.status_code, body)
        disposition = response.headers.get("Content-Disposition", "")
        filename = disposition.split("filename=")[1].strip('"') if "filename=" in disposition else ""
        return response.content, {
            "sha256": response.headers.get("X-Content-SHA256", ""),
            "content_type": response.headers.get("Content-Type", "application/octet-stream"),
            "filename": filename,
            "signature": response.headers.get("X-Content-Signature", ""),
            "signature_status": response.headers.get("X-Content-Signature-Status", ""),
            "signing_key": response.headers.get("X-Content-Signing-Key", ""),
        }

    async def upload_document(
        self, *, title: str, doc_type: str, filename: str, content: bytes, issued_on: str | None = None
    ) -> DocumentView:
        data = await self._send(
            "POST",
            routes.DOCUMENTS,
            files={"file": (filename, content, "application/pdf")},
            data={"title": title, "doc_type": doc_type, **({"issued_on": issued_on} if issued_on else {})},
        )
        return DocumentView.from_dict(data)

    # -- access requests -----------------------------------------------------

    async def list_access_requests(self, status: RequestStatus | str | None = None) -> list[AccessRequestView]:
        params = {"status": str(status)} if status else None
        return [AccessRequestView.from_dict(r) for r in await self._send("GET", routes.ACCESS_REQUESTS, params=params)]

    async def get_access_request(self, request_id: str) -> AccessRequestView:
        return AccessRequestView.from_dict(await self._send("GET", routes.ACCESS_REQUEST.format(id=request_id)))

    async def create_access_request(
        self, *, patient_id: str, document_id: str, purpose: str, requested_expiry: str
    ) -> AccessRequestView:
        body = {
            "patient_id": patient_id,
            "document_id": document_id,
            "purpose": purpose,
            "requested_expiry": requested_expiry,
        }
        return AccessRequestView.from_dict(await self._send("POST", routes.ACCESS_REQUESTS, json=body))

    async def decide(self, request_id: str, decision: str, note: str | None = None) -> DecisionResponse:
        body = {"decision": decision, **({"note": note} if note else {})}
        return DecisionResponse.from_dict(await self._send("POST", routes.DECISION.format(id=request_id), json=body))

    # -- consents / challenges / verify ---------------------------------------

    async def list_consents(self) -> list[ConsentGrantView]:
        return [ConsentGrantView.from_dict(c) for c in await self._send("GET", routes.CONSENTS)]

    async def revoke_consent(self, grant_id: str) -> ConsentGrantView:
        return ConsentGrantView.from_dict(await self._send("POST", routes.REVOKE.format(id=grant_id), json={}))

    async def create_challenge(self, grant_id: str) -> ChallengeCreated:
        return ChallengeCreated.from_dict(await self._send("POST", routes.CHALLENGES, json={"grant_id": grant_id}))

    async def decode_qr_photo(self, filename: str, content: bytes) -> tuple[bool, str | None]:
        """Read the QR code from a photo of the patient's screen: (found, token)."""
        data = await self._send("POST", routes.DECODE_QR, files={"file": (filename, content, "image/*")})
        return bool(data.get("found")), data.get("token")

    async def verify(self, token: str) -> VerifyResponse:
        return VerifyResponse.from_dict(await self._send("POST", routes.VERIFY, json={"token": token}))

    # -- audit ----------------------------------------------------------------

    async def list_audit_events(self) -> list[AuditEventView]:
        return [AuditEventView.from_dict(e) for e in await self._send("GET", routes.AUDIT_EVENTS)]

    async def audit_chain(self) -> ChainReportView:
        return ChainReportView.from_dict(await self._send("GET", routes.AUDIT_CHAIN))

    async def document_signature(self, document_id: str) -> dict:
        """The signature receipt of a document: signed fields, signature and public key."""
        return await self._send("GET", routes.DOCUMENT_SIGNATURE.format(id=document_id))

    async def audit_chain_export(self) -> tuple[bytes, dict]:
        """The chain as a JSON file (headers included, so the file name is kept)."""
        return await self.download_document(routes.AUDIT_CHAIN + "/export")
