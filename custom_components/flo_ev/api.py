"""Client for the (unofficial) FLO mobile app API.

Sign-in follows the FLO app: PingOne "pi.flow" with PKCE, then bearer tokens for https://emobility.flo.ca.
Home stations sold since 2023 (X3, X5, X6, X8 on recent firmware) are exposed under v3.1/homestation.

Several details (the app's User-Agent, the PingOne error codes, live sessions, session history paging, the
start and stop bodies, restricted access) come from jfchenier/ha-flo-ev, MIT licensed, Copyright (c) 2026
Jean-Francois Chenier.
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
# The app's HTTP stack (OkHttp) sends this on every request, PingOne included.
HEADERS = {"User-Agent": "okhttp/4.12.0"}
# Session history pages to follow through nextLink.
MAX_HISTORY_PAGES = 20

# PingOne answers that mean the credentials were refused. Anything else (NOT_FOUND when PingOne lost the
# flow, rate limits...) is worth retrying and must not start a reauthentication.
REJECTED_CODES = {"INVALID_CREDENTIALS", "PASSWORD_LOCKED_OUT", "USER_DISABLED", "ACCOUNT_DISABLED"}
# Flow statuses that need the user to act in the FLO app first.
USER_ACTION_STATUSES = {
    "AGREEMENT_CONSENT_REQUIRED": "accept the updated terms in the FLO app",
    "PASSWORD_EXPIRED": "change the password in the FLO app",
    "MUST_CHANGE_PASSWORD": "change the password in the FLO app",
    "VERIFICATION_CODE_REQUIRED": "verify the account in the FLO app",
}


class FloError(Exception):
    """FLO could not be reached or answered with an error."""


class FloAuthError(FloError):
    """The email or password was refused, or the account needs an action in the FLO app."""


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
        if new and new != self._refresh_token:  # PingOne rotates the refresh token on use
            self._refresh_token = new
            if self._on_refresh_token:
                self._on_refresh_token(new)

    async def _token_request(self, form: dict[str, str]) -> tuple[int, Any]:
        try:
            async with self._session.post(f"{PINGONE_BASE}/token", data=form, headers=HEADERS, timeout=TIMEOUT) as resp:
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
        # A fresh cookie jar for every sign-in: PingOne keeps the flow in cookies, and a cookie left by an
        # earlier sign-in makes the next flow answer NOT_FOUND.
        try:
            async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(), headers=HEADERS, timeout=TIMEOUT) as flow:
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
                if not href and (data or {}).get("id"):
                    href = f"{PINGONE_BASE.removesuffix('/as')}/flows/{data['id']}"
                if not href:
                    raise FloError("unexpected answer from FLO sign-in (authorize step)")
                async with flow.post(
                    href,
                    data=json.dumps({"username": self._email, "password": self._password}),
                    headers={"Content-Type": "application/vnd.pingidentity.usernamePassword.check+json"},
                ) as resp:
                    data = await resp.json(content_type=None)
                    status = resp.status
                if 400 <= status < 500:
                    details = ((data or {}).get("details") or [{}]) if isinstance(data, dict) else [{}]
                    code = details[0].get("code") or (data or {}).get("code") or status
                    if code in REJECTED_CODES or status == 401:
                        raise FloAuthError(f"FLO refused the email or password ({code})")
                    raise FloError(f"FLO sign-in failed (HTTP {status}, {code})")
                if not isinstance(data, dict):
                    raise FloError("unexpected answer from FLO sign-in (password step)")
                flow_status = data.get("status")
                if flow_status in USER_ACTION_STATUSES:
                    raise FloAuthError(f"{USER_ACTION_STATUSES[flow_status]} ({flow_status})")
                if not data.get("authorizeResponse") and data.get("resumeUrl"):
                    async with flow.get(data["resumeUrl"]) as resp:
                        data = await resp.json(content_type=None)
                code = ((data or {}).get("authorizeResponse") or {}).get("code") if isinstance(data, dict) else None
                if not code:
                    raise FloError(f"FLO sign-in did not return an authorization code ({flow_status})")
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
            raise FloError(f"FLO refused the token request (HTTP {status})")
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
    async def _call(self, method: str, path: str, body: Any = None) -> Any:
        url = path if path.startswith("http") else f"{API_BASE}/{path.lstrip('/')}"
        for attempt in (1, 2):
            token = await self._ensure_token(force=attempt == 2)
            headers = {**HEADERS, "Authorization": f"Bearer {token}"}
            if body is not None:
                headers["Content-Type"] = "application/json"
            try:
                async with self._session.request(
                    method,
                    url,
                    data=None if body is None else json.dumps(body),
                    headers=headers,
                    timeout=TIMEOUT,
                ) as resp:
                    if resp.status == 401 and attempt == 1:
                        continue  # token revoked: renew once
                    if resp.status >= 400:
                        detail = (await resp.text())[:200]
                        raise FloError(f"{method} {path}: HTTP {resp.status} {detail}".strip())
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

    async def user_sessions(self) -> list[dict[str, Any]]:
        """Open and recent sessions of the account, with live power, voltage, current and energy."""
        data = await self._call("GET", "v3.1/user/sessions")
        return data if isinstance(data, list) else []

    async def session_history(self, station_uid: str) -> dict[str, Any]:
        """Completed sessions (all pages) and the 31-day / 12-month totals."""
        data = await self._call("GET", f"v3.1/homestation/chargingstation/{station_uid}/session/history")
        if not isinstance(data, dict):
            return {"summary": {}, "sessions": []}
        sessions = list(data.get("sessions") or [])
        link, pages = data.get("nextLink"), 1
        while link and pages < MAX_HISTORY_PAGES:
            if link.startswith("http") and not link.startswith(API_BASE):
                _LOGGER.debug("Not following a history link outside the FLO API: %s", link)
                break
            page = await self._call("GET", link.removeprefix(API_BASE))
            if not isinstance(page, dict):
                break
            sessions.extend(page.get("sessions") or [])
            link, pages = page.get("nextLink"), pages + 1
        return {**data, "sessions": sessions, "nextLink": None}

    async def energy_rate(self, station_uid: str) -> Any:
        return await self._call("GET", f"v3.1/homestation/{station_uid}/energyRate")

    async def start_charging(self, station_uid: str, evse_id: str) -> None:
        # Both spellings: the app model names the field evseID, its serializer may send evseId.
        await self._call(
            "POST",
            f"v3.1/homestation/chargingstation/{station_uid}/session/start",
            {"evseId": evse_id, "evseID": evse_id},
        )

    async def stop_charging(self, station_uid: str) -> None:
        # The app sends no body.
        await self._call("POST", f"v3.1/homestation/chargingstation/{station_uid}/session/stop")

    async def set_configuration(self, station_uid: str, configurations: dict[str, Any]) -> None:
        """PUT the station's full configurations, like the app does when one setting changes."""
        await self._call("PUT", f"v3.1/homestation/{station_uid}/configuration", configurations)
