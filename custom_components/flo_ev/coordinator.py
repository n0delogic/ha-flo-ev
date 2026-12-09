"""Polls the FLO cloud for every home station of the account."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import parse
from .api import FloApi, FloAuthError, FloError
from .const import ACTIVE_SCAN_INTERVAL, DOMAIN, HISTORY_INTERVAL, ISSUES_URL, SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)
STORAGE_VERSION = 1

type FloConfigEntry = ConfigEntry[FloCoordinator]


@dataclass
class StationData:
    """Everything the entities of one station read."""

    state: dict[str, Any]
    config: dict[str, Any] = field(default_factory=dict)
    session: dict[str, Any] | None = None
    last_session: dict[str, Any] | None = None
    totals: dict[str, float | None] = field(default_factory=dict)
    rate: float | None = None
    lifetime_kwh: float | None = None
    history_updated: datetime | None = None


class FloCoordinator(DataUpdateCoordinator[dict[str, StationData]]):
    """Station and live session every minute (30 s while charging), history every 10 minutes and after a session."""

    config_entry: FloConfigEntry

    def __init__(self, hass: HomeAssistant, entry: FloConfigEntry, api: FloApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=SCAN_INTERVAL)
        self.api = api
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        # uid -> {"wh": energy of counted sessions, "seen": [session ids], "since": ISO date}
        self._lifetime: dict[str, dict[str, Any]] = {}
        # uid -> {"start": ISO date, "kwh": float, "open": bool}: the session being charged, kept until the
        # history lists it, so the lifetime total never steps back.
        self._live: dict[str, dict[str, Any]] = {}
        self._last_total: dict[str, float] = {}
        self._next_history: datetime | None = None
        self.force_history = False
        self.legacy_issue_id = f"legacy_stations_{entry.entry_id}"
        self.raw: dict[str, Any] = {}

    async def async_load_store(self) -> None:
        self._lifetime = (await self._store.async_load() or {}).get("stations", {})

    def _save(self) -> None:
        self._store.async_delay_save(lambda: {"stations": self._lifetime}, 5)

    async def _async_update_data(self) -> dict[str, StationData]:
        try:
            response = await self.api.home_stations()
            sessions = await self.api.user_sessions()
        except FloAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except FloError as err:
            raise UpdateFailed(str(err)) from err
        self.raw = {"home_stations": response, "user_sessions": sessions}
        self._report_legacy(parse.legacy_count(response))

        previous = self.data or {}
        now = dt_util.utcnow()
        refresh_history = self.force_history or self._next_history is None or now >= self._next_history
        result: dict[str, StationData] = {}
        charging_somewhere = False

        for station in parse.stations(response):
            state = parse.station_state(station)
            uid = state["uid"]
            old = previous.get(uid)
            data = StationData(state=state, config=parse.configurations(station))
            data.session = parse.live_session(sessions, state["ids"])
            if old:
                data.last_session, data.totals, data.rate = old.last_session, old.totals, old.rate
                data.history_updated = old.history_updated

            session_ended = self._track_live(uid, data.session) or bool(
                old and old.state.get("charging") and not state["charging"]
            )
            if data.session and data.session["open"] and data.session["state"] != "NotCharging":
                charging_somewhere = True

            if refresh_history or session_ended:
                try:
                    history = await self.api.session_history(uid)
                    try:
                        rate_response = await self.api.energy_rate(uid)
                    except FloError as err:
                        _LOGGER.debug("Energy rate unavailable for %s: %s", uid, err)
                        rate_response = None
                except FloAuthError as err:
                    raise ConfigEntryAuthFailed(str(err)) from err
                except FloError as err:
                    _LOGGER.warning("Could not read the charging history: %s", err)
                else:
                    data.last_session = parse.last_session(history)
                    data.totals = parse.totals(history)
                    data.rate = parse.energy_rate(rate_response, data.last_session)
                    data.history_updated = now
                    self._count_sessions(uid, history, now)
            data.lifetime_kwh = self._lifetime_kwh(uid)
            result[uid] = data

        if refresh_history:
            self._next_history = now + HISTORY_INTERVAL
            self.force_history = False
        # Poll faster while a car charges, so power and energy stay current.
        self.update_interval = ACTIVE_SCAN_INTERVAL if charging_somewhere else SCAN_INTERVAL
        return result

    # ------------------------------------------------------------------ lifetime energy
    def _track_live(self, uid: str, session: dict[str, Any] | None) -> bool:
        """Follow the open session. True when it just closed (time to read the history)."""
        live = self._live.get(uid)
        if session and session["open"]:
            same = live is not None and live["open"] and live["start"] == session["start"]
            kwh = max(session["energy_kwh"], live["kwh"] if same else 0.0)
            self._live[uid] = {"start": session["start"], "kwh": kwh, "open": True}
            return False
        if live and live["open"]:
            live["open"] = False  # ended: kept as pending until the history lists it
            return True
        return False

    def _count_sessions(self, uid: str, history: Any, now: datetime) -> None:
        life = self._lifetime.get(uid)
        if life is None:
            # First run: every completed session already in the history is the starting total.
            wh, ids = parse.new_completed_energy(history, set())
            self._lifetime[uid] = {"wh": round(wh, 1), "seen": ids[-1000:], "since": now.isoformat()}
            self._save()
        elif "since" not in life:
            # Upgrade from 0.1: the history now has every page. Older pages are not new energy.
            life["since"] = now.isoformat()
            _, ids = parse.new_completed_energy(history, set(life["seen"]))
            life["seen"] = (life["seen"] + ids)[-1000:]
            self._save()
        else:
            wh, ids = parse.new_completed_energy(history, set(life["seen"]), since=life["since"])
            if ids:
                life["wh"] = round(life["wh"] + wh, 1)
                life["seen"] = (life["seen"] + ids)[-1000:]
                self._save()
        live = self._live.get(uid)
        if live and not live["open"] and parse.has_session_started(history, live["start"]):
            del self._live[uid]  # its final energy is now in the counted total

    def _lifetime_kwh(self, uid: str) -> float | None:
        life = self._lifetime.get(uid)
        if life is None:
            return None
        total = life["wh"] / 1000 + (self._live.get(uid) or {}).get("kwh", 0.0)
        # Never step back (a reset would be counted again by the Energy dashboard), restarts included.
        previous = max(self._last_total.get(uid, 0.0), life.get("last", 0.0))
        total = round(max(total, previous), 3)
        self._last_total[uid] = total
        if total > life.get("last", 0.0):
            life["last"] = total
            self._save()
        return total

    # ------------------------------------------------------------------ repairs
    def _report_legacy(self, count: int) -> None:
        """A Repairs notice while the account has older stations, which this integration cannot read."""
        if not count:
            ir.async_delete_issue(self.hass, DOMAIN, self.legacy_issue_id)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self.legacy_issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="legacy_stations",
            translation_placeholders={"count": str(count), "issues_url": ISSUES_URL},
            learn_more_url=ISSUES_URL,
        )
