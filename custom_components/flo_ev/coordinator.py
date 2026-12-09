"""Polls the FLO cloud for every home station of the account."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import parse
from .api import FloApi, FloAuthError, FloError
from .const import DOMAIN, HISTORY_INTERVAL, SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)
STORAGE_VERSION = 1

type FloConfigEntry = ConfigEntry[FloCoordinator]


@dataclass
class StationData:
    """Everything the entities of one station read."""

    state: dict[str, Any]
    last_session: dict[str, Any] | None = None
    totals: dict[str, float | None] = field(default_factory=dict)
    rate: float | None = None
    lifetime_kwh: float | None = None
    history_updated: datetime | None = None


class FloCoordinator(DataUpdateCoordinator[dict[str, StationData]]):
    """Station state every minute, session history every ten minutes and whenever a session ends."""

    config_entry: FloConfigEntry

    def __init__(self, hass: HomeAssistant, entry: FloConfigEntry, api: FloApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=SCAN_INTERVAL)
        self.api = api
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self._lifetime: dict[str, dict[str, Any]] = {}  # uid -> {"wh": float, "seen": [session ids]}
        self._next_history: datetime | None = None
        self.force_history = False

    async def async_load_store(self) -> None:
        self._lifetime = (await self._store.async_load() or {}).get("stations", {})

    async def _async_update_data(self) -> dict[str, StationData]:
        try:
            stations = parse.stations(await self.api.home_stations())
        except FloAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except FloError as err:
            raise UpdateFailed(str(err)) from err

        previous = self.data or {}
        now = dt_util.utcnow()
        refresh_history = self.force_history or self._next_history is None or now >= self._next_history
        result: dict[str, StationData] = {}
        store_changed = False

        for station in stations:
            state = parse.station_state(station)
            uid = state["uid"]
            old = previous.get(uid)
            data = StationData(state=state)
            if old:
                data.last_session, data.totals, data.rate = old.last_session, old.totals, old.rate
                data.history_updated = old.history_updated
            session_ended = bool(old and old.state.get("charging") and not state["charging"])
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
                    store_changed |= self._count_sessions(uid, history)
            life = self._lifetime.get(uid)
            data.lifetime_kwh = round(life["wh"] / 1000, 2) if life else None
            result[uid] = data

        if refresh_history:
            self._next_history = now + HISTORY_INTERVAL
            self.force_history = False
        if store_changed:
            self._store.async_delay_save(lambda: {"stations": self._lifetime}, 5)
        return result

    def _count_sessions(self, uid: str, history: Any) -> bool:
        life = self._lifetime.setdefault(uid, {"wh": 0.0, "seen": []})
        wh, ids = parse.new_completed_energy(history, set(life["seen"]))
        if not ids:
            return False
        life["wh"] = round(life["wh"] + wh, 1)
        # Oldest first; the history endpoint only returns recent sessions, so a bounded list is enough.
        life["seen"] = (life["seen"] + ids)[-1000:]
        return True
