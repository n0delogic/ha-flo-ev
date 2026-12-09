"""Sign-in and API calls, with FLO and PingOne answers simulated."""

from __future__ import annotations

import re

import aiohttp
import pytest
from aioresponses import aioresponses

from custom_components.flo_ev.api import FloApi, FloAuthError
from custom_components.flo_ev.const import API_BASE, PINGONE_BASE

FLOW = "https://auth.pingone.ca/flows/abc"
RESUME = "https://auth.pingone.ca/resume?flowId=abc"


def _login_ok(m: aioresponses, password_status: int = 200, flow_status: str = "COMPLETED") -> None:
    m.post(f"{PINGONE_BASE}/authorize", payload={"_links": {"usernamePassword.check": {"href": FLOW}}})
    m.post(FLOW, status=password_status, payload={"status": flow_status, "resumeUrl": RESUME})
    m.get(RESUME, payload={"authorizeResponse": {"code": "code-1"}})


async def test_login_then_call() -> None:
    tokens: list[str] = []
    async with aiohttp.ClientSession() as session:
        api = FloApi(session, "user@example.com", "secret", on_refresh_token=tokens.append)
        with aioresponses() as m:
            _login_ok(m)
            m.post(f"{PINGONE_BASE}/token", payload={"access_token": "a1", "refresh_token": "r1", "expires_in": 3600})
            m.get(f"{API_BASE}/v3.1/homestation", payload={"ocpiHomeStations": []})
            assert await api.home_stations() == {"ocpiHomeStations": []}
            # The token request carries the PKCE verifier and the authorization code.
            token_call = next(v for k, v in m.requests.items() if k[1].path.endswith("/token"))[0]
            assert token_call.kwargs["data"]["code"] == "code-1" and token_call.kwargs["data"]["code_verifier"]
            api_call = next(v for k, v in m.requests.items() if k[1].path.endswith("/homestation"))[0]
            assert api_call.kwargs["headers"]["Authorization"] == "Bearer a1"
    assert tokens == ["r1"]


async def test_refresh_token_is_used_first() -> None:
    async with aiohttp.ClientSession() as session:
        api = FloApi(session, "user@example.com", "secret", refresh_token="r0")
        with aioresponses() as m:
            m.post(f"{PINGONE_BASE}/token", payload={"access_token": "a2", "expires_in": 3600})
            m.post(f"{API_BASE}/v3.1/homestation/chargingstation/uid/session/start", status=200, body="")
            await api.start_charging("uid", "1")
            assert not any(k[1].path.endswith("/authorize") for k in m.requests)
            start = next(v for k, v in m.requests.items() if k[1].path.endswith("/start"))[0]
            assert start.kwargs["json"] == {"evseID": "1"}


async def test_revoked_token_is_renewed_once() -> None:
    async with aiohttp.ClientSession() as session:
        api = FloApi(session, "user@example.com", "secret", refresh_token="r0")
        with aioresponses() as m:
            m.post(f"{PINGONE_BASE}/token", payload={"access_token": "a1", "expires_in": 3600}, repeat=True)
            m.get(f"{API_BASE}/v3.1/homestation", status=401)
            m.get(f"{API_BASE}/v3.1/homestation", payload={"ok": True})
            assert await api.home_stations() == {"ok": True}


@pytest.mark.parametrize(("status", "flow_status"), [(400, "FAILED"), (200, "MFA_REQUIRED")])
async def test_wrong_password(status: int, flow_status: str) -> None:
    async with aiohttp.ClientSession() as session:
        api = FloApi(session, "user@example.com", "wrong")
        with aioresponses() as m:
            _login_ok(m, status, flow_status)
            with pytest.raises(FloAuthError):
                await api.authenticate()


async def test_refused_refresh_falls_back_to_password() -> None:
    async with aiohttp.ClientSession() as session:
        api = FloApi(session, "user@example.com", "secret", refresh_token="old")
        with aioresponses() as m:
            m.post(f"{PINGONE_BASE}/token", status=400, payload={"error": "invalid_grant"})
            _login_ok(m)
            m.post(f"{PINGONE_BASE}/token", payload={"access_token": "a3", "expires_in": 3600})
            await api.authenticate()
            assert any(re.search("/authorize$", k[1].path) for k in m.requests)
