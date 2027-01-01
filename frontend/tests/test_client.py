"""ApiClient behaviour without a network: error mapping, UNKNOWN on failure, token handling."""

import httpx
import pytest
from athenop_shared.client import ApiClient
from athenop_shared.enums import ErrorCode
from athenop_shared.rules import ApiError


async def test_network_failure_raises_unavailable_never_verified():
    def boom(request):
        raise httpx.ConnectError("down")

    api = ApiClient("http://backend.invalid")
    await api._http.aclose()
    api._http = httpx.AsyncClient(transport=httpx.MockTransport(boom), base_url="http://backend.invalid")
    with pytest.raises(ApiError) as exc:
        await api.verify("x" * 48)
    assert exc.value.code == str(ErrorCode.UNAVAILABLE) and exc.value.status == 503
    await api._http.aclose()


async def test_timeout_maps_to_unavailable():
    def slow(request):
        raise httpx.ReadTimeout("slow")

    api = ApiClient("http://backend.invalid")
    await api._http.aclose()
    api._http = httpx.AsyncClient(transport=httpx.MockTransport(slow), base_url="http://backend.invalid")
    with pytest.raises(ApiError) as exc:
        await api.list_audit_events()
    assert exc.value.code == str(ErrorCode.UNAVAILABLE)


async def test_error_contract_is_parsed_and_safe():
    def handler(request):
        return httpx.Response(
            409, json={"error": "REQUEST_NOT_PENDING", "message": "This request was already decided."}
        )

    api = ApiClient("http://backend.invalid")
    await api._http.aclose()
    api._http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://backend.invalid")
    with pytest.raises(ApiError) as exc:
        await api.decide("abc", "APPROVE")
    assert exc.value.status == 409 and exc.value.user_message == "This request was already decided."


async def test_token_is_kept_in_memory_and_cleared_on_logout():
    calls = []

    def handler(request):
        calls.append(request.headers.get("Authorization"))
        if request.url.path.endswith("/login"):
            return httpx.Response(
                200,
                json={
                    "token": "abc123",
                    "expiry": "2026-12-18T17:00:00Z",
                    "id": "0b6f2c1e-5a1d-4f7e-9d2a-3c1f7a8b9e01",
                    "email": "patient@demo.test",
                    "full_name": "Alex Example",
                    "is_patient": True,
                    "patient_ref": "PAT-1",
                    "memberships": [],
                },
            )
        if request.url.path.endswith("/logout"):
            return httpx.Response(204)
        return httpx.Response(
            200,
            json={
                "id": "0b6f2c1e-5a1d-4f7e-9d2a-3c1f7a8b9e01",
                "email": "patient@demo.test",
                "full_name": "Alex Example",
                "is_patient": True,
                "patient_ref": "PAT-1",
                "memberships": [],
            },
        )

    api = ApiClient("http://backend.invalid")
    await api._http.aclose()
    api._http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://backend.invalid")
    me = await api.login("patient@demo.test", "pw")
    assert me.is_patient and api.is_signed_in and calls[1] == "Token abc123"
    await api.logout()
    assert not api.is_signed_in and "Authorization" not in api._http.headers
    await api._http.aclose()
