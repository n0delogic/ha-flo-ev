"""Client for the (unofficial) FLO mobile app API.

Sign-in follows the FLO app: PingOne "pi.flow" with PKCE, then bearer tokens for https://emobility.flo.ca.
Home stations sold since 2023 (X3, X5, X6, X8 on recent firmware) are exposed under v3.1/homestation.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import time
from collections.abc import Callable
from typing import Any

import aiohttp

from .const import API_BASE, PINGONE_BASE, PINGONE_CLIENT_ID, SCOPE

_LOGGER = logging.getLogger(__name__)
TIMEOUT = aiohttp.ClientTimeout(total=30)


class FloError(Exception):
    """FLO could not be reached or answered with an error."""


class FloAuthError(FloError):
    """The email or password was refused, or the session can no longer be renewed."""


class FloApi:
    """Signs in to a FLO account and calls the app API."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        email: str,
        password: str,
        refresh_token: str | None = None,
        on_refresh_token: Callable[[str], None] | None = None,
    ) -> None:
        self._session = session
        self._email = email
        self._password = password
        self._refresh_token = refresh_token
        self._on_refresh_token = on_refresh_token
        self._access_token: str | None = None
        self._expires = 0.0
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------ authentication
    def _store(self, data: dict[str, Any]) -> None:
        self._access_token = data["access_token"]
        self._expires = time.monotonic() + int(data.get("expires_in", 3600)) - 120
        new = data.get("refresh_token")
        if new and new != self._refresh_token:
            self._refresh_token = new
            if self._on_refresh_token:
                self._on_refresh_token(new)

    async def _token_request(self, form: dict[str, str]) -> tuple[int, Any]:
        try:
            async with self._session.post(f"{PINGONE_BASE}/token", data=form, timeout=TIMEOUT) as resp:
                return resp.status, await resp.json(content_type=None)
        except (TimeoutError, aiohttp.ClientError, ValueError) as err:
            raise FloError(f"cannot reach FLO sign-in: {err}") from err

    async def _refresh(self) -> bool:
        if not self._refresh_token:
            return False
        status, data = await self._token_request(
            {"refresh_token": self._refresh_token, "client_id": PINGONE_CLIENT_ID, "grant_type": "refresh_token"}
        )
        if status == 200 and isinstance(data, dict) and data.get("access_token"):
            self._store(data)
            return True
        _LOGGER.debug("Refresh token refused (HTTP %s), signing in again", status)
        return False

    async def _login(self) -> None:
        if not (self._email and self._password):
            raise FloAuthError("missing email or password")
        verifier = base64.urlsafe_b64encode(os.urandom(40)).rstrip(b"=").decode()
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        # A dedicated cookie jar: PingOne keeps the flow state in cookies.
        jar = aiohttp.CookieJar()
        try:
            async with aiohttp.ClientSession(cookie_jar=jar, timeout=TIMEOUT) as flow:
                async with flow.post(
                    f"{PINGONE_BASE}/authorize",
                    data={
                        "client_id": PINGONE_CLIENT_ID,
                        "response_mode": "pi.flow",
                        "response_type": "code",
                        "scope": SCOPE,
                        "code_challenge_method": "S256",
                        "code_challenge": challenge,
                    },
                ) as resp:
                    data = await resp.json(content_type=None) if resp.status == 200 else None
                href = (((data or {}).get("_links") or {}).get("usernamePassword.check") or {}).get("href")
                if not href:
                    raise FloError("unexpected answer from FLO sign-in (authorize step)")
                async with flow.post(
                    href,
                    json={"username": self._email, "password": self._password},
                    headers={"Content-Type": "application/vnd.pingidentity.usernamePassword.check+json"},
                ) as resp:
                    data = await resp.json(content_type=None)
                    status = resp.status
                if status in (400, 401) or not isinstance(data, dict) or data.get("status") != "COMPLETED":
                    raise FloAuthError("FLO refused the email or password")
                async with flow.get(
                    data["resumeUrl"], headers={"Content-Type": "application/vnd.pingidentity.user.register+json"}
                ) as resp:
                    data = await resp.json(content_type=None)
                code = ((data or {}).get("authorizeResponse") or {}).get("code") if isinstance(data, dict) else None
                if not code:
                    raise FloError("FLO sign-in did not return an authorization code")
        except (TimeoutError, aiohttp.ClientError, ValueError) as err:
            raise FloError(f"cannot reach FLO sign-in: {err}") from err
        status, data = await self._token_request(
            {
                "code": code,
                "code_verifier": verifier,
                "client_id": PINGONE_CLIENT_ID,
                "grant_type": "authorization_code",
            }
        )
        if status != 200 or not isinstance(data, dict) or not data.get("access_token"):
            raise FloAuthError(f"FLO refused the token request (HTTP {status})")
        self._store(data)
        _LOGGER.debug("Signed in to FLO")

    async def _ensure_token(self, force: bool = False) -> str:
        async with self._lock:
            stale = force or not self._access_token or time.monotonic() > self._expires
            if stale and not await self._refresh():
                await self._login()
            assert self._access_token
            return self._access_token

    async def authenticate(self) -> None:
        """Sign in now (used by the config flow to check the credentials)."""
        await self._ensure_token(force=True)

    # ------------------------------------------------------------------ API calls
    async def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        url = f"{API_BASE}/{path.lstrip('/')}"
        for attempt in (1, 2):
            token = await self._ensure_token(force=attempt == 2)
            try:
                async with self._session.request(
                    method, url, json=body, headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT
                ) as resp:
                    if resp.status == 401 and attempt == 1:
                        continue  # token revoked: renew once
                    if resp.status >= 400:
                        raise FloError(f"{method} {path}: HTTP {resp.status}")
                    if resp.status == 204:
                        return None
                    text = await resp.text()
            except (TimeoutError, aiohttp.ClientError) as err:
                raise FloError(f"{method} {path}: {err}") from err
            if not text:
                return None
            try:
                return json.loads(text)
            except ValueError:
                return text
        raise FloAuthError("FLO keeps refusing the session")

    async def home_stations(self) -> Any:
        return await self._call("GET", "v3.1/homestation")

    async def session_history(self, station_uid: str) -> Any:
        return await self._call("GET", f"v3.1/homestation/chargingstation/{station_uid}/session/history")

    async def energy_rate(self, station_uid: str) -> Any:
        return await self._call("GET", f"v3.1/homestation/{station_uid}/energyRate")

    async def start_charging(self, station_uid: str, evse_id: str) -> None:
        await self._call("POST", f"v3.1/homestation/chargingstation/{station_uid}/session/start", {"evseID": evse_id})

    async def stop_charging(self, station_uid: str, evse_id: str) -> None:
        await self._call("POST", f"v3.1/homestation/chargingstation/{station_uid}/session/stop", {"evseID": evse_id})
