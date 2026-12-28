import httpx

from .enums import Decision
from .schemas import (
    AccessRequestView,
    ChallengeCreated,
    ConsentGrantView,
    CreateAccessRequest,
    DecisionRequest,
    LoginRequest,
    LoginResponse,
    PatientSummary,
    VerifyRequest,
    VerifyResult,
)


class ApiClient:
    def __init__(self, base_url: str, token: str | None = None):
        self._client = httpx.Client(base_url=base_url.rstrip("/"), timeout=10.0)
        self.token = token

    def _headers(self) -> dict[str, str]:
        if not self.token:
            return {}
        return {"Authorization": f"Token {self.token}"}

    def login(self, email: str, password: str) -> LoginResponse:
        payload = LoginRequest(email=email, password=password)
        response = self._client.post("/api/auth/login", json=payload.model_dump())
        response.raise_for_status()
        return LoginResponse.model_validate(response.json())

    def list_patients(self) -> list[PatientSummary]:
        response = self._client.get("/api/patients", headers=self._headers())
        response.raise_for_status()
        return [PatientSummary.model_validate(item) for item in response.json()]

    def create_access_request(self, payload: CreateAccessRequest) -> AccessRequestView:
        response = self._client.post(
            "/api/access-requests",
            json=payload.model_dump(mode="json"),
            headers=self._headers(),
        )
        response.raise_for_status()
        return AccessRequestView.model_validate(response.json())

    def decide_access_request(
        self, request_id: int, decision: Decision
    ) -> AccessRequestView:
        payload = DecisionRequest(decision=decision)
        response = self._client.post(
            f"/api/access-requests/{request_id}/decision",
            json=payload.model_dump(mode="json"),
            headers=self._headers(),
        )
        response.raise_for_status()
        return AccessRequestView.model_validate(response.json())

    def list_consents(self) -> list[ConsentGrantView]:
        response = self._client.get("/api/consents", headers=self._headers())
        response.raise_for_status()
        return [ConsentGrantView.model_validate(item) for item in response.json()]

    def create_challenge(self, grant_id: int) -> ChallengeCreated:
        response = self._client.post(
            "/api/verification-challenges",
            json={"grant_id": grant_id},
            headers=self._headers(),
        )
        response.raise_for_status()
        return ChallengeCreated.model_validate(response.json())

    def verify(self, token: str) -> VerifyResult:
        payload = VerifyRequest(token=token)
        response = self._client.post(
            "/api/verify",
            json=payload.model_dump(),
            headers=self._headers(),
        )
        response.raise_for_status()
        return VerifyResult.model_validate(response.json())
