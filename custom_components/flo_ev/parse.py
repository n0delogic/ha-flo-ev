"""Pure helpers that turn FLO API responses into values. No Home Assistant imports, so they are easy to test.

The live session rules (which session belongs to a station, null amperage and voltage) follow
jfchenier/ha-flo-ev, MIT licensed, Copyright (c) 2026 Jean-Francois Chenier.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

# OCPI connector status -> entity state (lower case, translated in strings.json).
STATUS_MAP: dict[str, str] = {
    "Available": "available",
    "Preparing": "plugged_in",
    "Charging": "charging",
    "SuspendedEV": "suspended_ev",
    "SuspendedEVSE": "suspended_evse",
    "Finishing": "finished",
    "Reserved": "reserved",
    "Unavailable": "not_available",
    "Faulted": "faulted",
    "Blocked": "blocked",
    "Inoperative": "out_of_order",
    "OutOfOrder": "out_of_order",
}
# "unavailable" and "unknown" are reserved by Home Assistant: an unknown status gives the unknown state (None).
STATUS_OPTIONS: list[str] = sorted(set(STATUS_MAP.values()))
PLUGGED_IN: frozenset[str] = frozenset({"Preparing", "Charging", "SuspendedEV", "SuspendedEVSE", "Finishing"})


def stations(response: Any) -> list[dict[str, Any]]:
    """Home stations of the account (FLO Home X3/X5/X6/X8 managed through the OCPI home station API)."""
    if not isinstance(response, dict):
        return []
    return [s for s in response.get("ocpiHomeStations") or [] if isinstance(s, dict) and s.get("chargingStationUid")]


def legacy_count(response: Any) -> int:
    """Older home stations (G5, X3 on old firmware) use another API and are not supported."""
    return len(response.get("legacyHomeStations") or []) if isinstance(response, dict) else 0


def station_ids(station: dict[str, Any]) -> set[str]:
    return {station[k] for k in ("chargingStationUid", "chargingStationId") if station.get(k)}


def configurations(station: dict[str, Any]) -> dict[str, Any]:
    """stationPreferences.configurations is {name: {value, version}}."""
    return dict((station.get("stationPreferences") or {}).get("configurations") or {})


def station_state(station: dict[str, Any]) -> dict[str, Any]:
    """Flatten a home station into the values the entities need."""
    evse = station.get("evse") or {}
    raw = evse.get("status") or "Unknown"
    connectors = evse.get("connectors") or [{}]
    return {
        "uid": station.get("chargingStationUid"),
        "serial": station.get("physicalReference"),
        "name": (station.get("stationPreferences") or {}).get("nickname") or station.get("model") or "FLO Home",
        "model": station.get("model") or "FLO Home",
        "firmware": station.get("firmwareVersion"),
        "online": station.get("connectionStatus") == "Online",
        "raw_status": raw,
        "status": STATUS_MAP.get(raw),
        "plugged_in": raw in PLUGGED_IN,
        "charging": raw == "Charging",
        "max_current": connectors[0].get("maxAmperage"),
        "evse_id": str(evse.get("id") or "1"),
        "can_start_stop": "RemoteStartStop" in (evse.get("capabilities") or []),
        "last_updated": evse.get("lastUpdated") or station.get("lastUpdated"),
        "schedule_enabled": (station.get("schedule") or {}).get("isEnabled"),
        "upcoming_demand_response": len((station.get("demandResponse") or {}).get("upcoming") or []),
        "ids": station_ids(station),
        "restricted_access": (configurations(station).get("restrictedAccess") or {}).get("value")
        if isinstance(configurations(station).get("restrictedAccess"), dict)
        else None,
    }


ENDED_SESSION_STATES = ("SessionEnded", "Completed")


def _float(value: Any) -> float:
    """The API sends null for amperage and voltage when nothing flows."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def live_session(sessions: Any, ids: set[str]) -> dict[str, Any] | None:
    """The station's open session (or, when all ended, the latest one), like the FLO app picks it."""
    mine = [s for s in sessions or [] if isinstance(s, dict) and (s.get("station") or {}).get("id") in ids]
    if not mine:
        return None
    open_ = [s for s in mine if s.get("sessionState") not in ENDED_SESSION_STATES]
    s = max(open_ or mine, key=lambda x: x.get("startDate") or "")
    amps, volts = _float(s.get("amperage")), _float(s.get("voltage"))
    return {
        "id": s.get("id"),
        "state": s.get("sessionState") or "Unknown",
        "open": s.get("sessionState") not in ENDED_SESSION_STATES,
        "start": s.get("startDate"),
        "power_w": round(amps * volts),
        "voltage": volts,
        "current": amps,
        "energy_kwh": round(_float(s.get("energyTransferredWh")) / 1000, 3),
    }


def _minutes(start: str | None, end: str | None) -> int | None:
    try:
        return round((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds() / 60)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def completed_sessions(history: Any) -> list[dict[str, Any]]:
    if not isinstance(history, dict):
        return []
    return [s for s in history.get("sessions") or [] if isinstance(s, dict) and s.get("endDate")]


def last_session(history: Any) -> dict[str, Any] | None:
    """Most recent completed session (a session in progress has no end date yet)."""
    sessions = completed_sessions(history)
    if not sessions:
        return None
    s = max(sessions, key=lambda x: x.get("endDate") or "")
    return {
        "id": s.get("uid"),
        "energy_kwh": round((s.get("energyTransferredWh") or 0) / 1000, 2),
        "cost": round(s.get("energyCost") or 0, 2),
        "rate": s.get("energyRate"),
        "start": s.get("startDate"),
        "end": s.get("endDate"),
        "duration_min": _minutes(s.get("startDate"), s.get("endDate")),
    }


def totals(history: Any) -> dict[str, float | None]:
    summary = (history or {}).get("summary") or {} if isinstance(history, dict) else {}
    m31, m12 = summary.get("last31Days") or {}, summary.get("last12Months") or {}

    def kwh(block: dict) -> float | None:
        wh = block.get("energyTransferredWh")
        return None if wh is None else round(wh / 1000, 1)

    def cost(block: dict) -> float | None:
        c = block.get("energyCost")
        return None if c is None else round(c, 2)

    return {"energy_31d": kwh(m31), "cost_31d": cost(m31), "energy_12m": kwh(m12), "cost_12m": cost(m12)}


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, dict):
        for key in ("rate", "price", "value", "energyRate", "amount"):
            if isinstance(value.get(key), (int, float)) and not isinstance(value.get(key), bool):
                return float(value[key])
    return None


def energy_rate(rate_response: Any, last: dict[str, Any] | None) -> float | None:
    """Rate FLO applies, in currency per kWh.

    1. The rate of the last session: FLO recomputes sessions with the account's active rate.
    2. Otherwise the tariff named by activeTariffType in the energyRate response (regional or custom).
    """
    if last and _number(last.get("rate")) is not None:
        return _number(last.get("rate"))
    if isinstance(rate_response, dict):
        active = str(rate_response.get("activeTariffType") or "").lower()
        keys = [k for k in rate_response if isinstance(k, str) and "tariff" in k.lower() and k != "activeTariffType"]
        keys.sort(key=lambda k: 0 if active and active in k.lower() else 1)
        for key in keys:
            number = _number(rate_response.get(key))
            if number is not None:
                return number
    return None


def _when(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def new_completed_energy(history: Any, seen: set[str], since: str | None = None) -> tuple[float, list[str]]:
    """Energy (Wh) of completed sessions not counted yet, and their ids. Feeds the lifetime energy sensor.

    With since, only sessions that ended after it count: older history pages are not new energy.
    """
    limit = _when(since) if since else None
    wh, ids = 0.0, []
    for s in sorted(completed_sessions(history), key=lambda x: x.get("endDate") or ""):
        uid = s.get("uid")
        if not uid or uid in seen:
            continue
        end = _when(s.get("endDate"))
        if limit and end and end < limit:
            continue
        wh += float(s.get("energyTransferredWh") or 0)
        ids.append(uid)
    return wh, ids


def has_session_started(history: Any, start: str | None, tolerance_s: int = 300) -> bool:
    """True when the history lists a completed session that started at that time (ids differ between the
    live list and the history)."""
    when = _when(start)
    if when is None:
        return False
    for s in completed_sessions(history):
        other = _when(s.get("startDate"))
        if other and abs((other - when).total_seconds()) <= tolerance_s:
            return True
    return False
