"""Parsing of FLO API answers."""

from __future__ import annotations

from custom_components.flo_ev import parse

from . import fixtures


def test_station_state_available() -> None:
    s = parse.station_state(parse.stations(fixtures.HOME_STATIONS)[0])
    assert s["online"] and s["status"] == "available"
    assert not s["plugged_in"] and not s["charging"]
    assert s["max_current"] == 48 and s["evse_id"] == "1" and s["can_start_stop"]
    assert s["name"] == "Garage" and s["serial"] == "TEST001" and s["model"] == "FLO Home X6"


def test_station_state_charging_and_unknown_status() -> None:
    s = parse.station_state(parse.stations(fixtures.stations("Charging"))[0])
    assert s["status"] == "charging" and s["charging"] and s["plugged_in"]
    s = parse.station_state(parse.stations(fixtures.stations("SomethingNew"))[0])
    assert s["status"] is None
    assert "unavailable" not in parse.STATUS_OPTIONS and "unknown" not in parse.STATUS_OPTIONS
    assert parse.station_state(parse.stations(fixtures.stations("Unavailable"))[0])["status"] == "not_available"


def test_stations_ignores_bad_answers() -> None:
    assert parse.stations(None) == [] and parse.stations("oops") == [] and parse.stations({}) == []


def test_last_session_skips_session_in_progress() -> None:
    last = parse.last_session(fixtures.HISTORY)
    assert last["id"] == "session-a" and last["energy_kwh"] == 41.23 and last["cost"] == 4.54
    assert last["duration_min"] == 750 and last["rate"] == 0.11
    assert parse.last_session({"sessions": []}) is None


def test_totals() -> None:
    assert parse.totals(fixtures.HISTORY) == {
        "energy_31d": 450.0,
        "cost_31d": 50.25,
        "energy_12m": 5500.0,
        "cost_12m": 600.5,
    }
    assert parse.totals(None) == {"energy_31d": None, "cost_31d": None, "energy_12m": None, "cost_12m": None}


def test_energy_rate() -> None:
    # The last session carries the rate FLO really applies (custom rate set in the app).
    assert parse.energy_rate(fixtures.ENERGY_RATE, {"rate": 0.11}) == 0.11
    # Without a session, the tariff named by activeTariffType wins.
    custom = {"activeTariffType": "Custom", "regionalTariff": {"rate": 0.078}, "customTariff": {"rate": 0.11}}
    assert parse.energy_rate(custom, None) == 0.11
    assert parse.energy_rate(fixtures.ENERGY_RATE, None) == 0.078
    assert parse.energy_rate({}, None) is None


def test_new_completed_energy_counts_each_session_once() -> None:
    wh, ids = parse.new_completed_energy(fixtures.HISTORY, set())
    assert round(wh, 1) == 79999.9 and ids == ["session-b", "session-a"]  # oldest first
    assert parse.new_completed_energy(fixtures.HISTORY, set(ids)) == (0.0, [])


def test_new_completed_energy_since() -> None:
    # Only sessions that ended after "since" are new energy.
    wh, ids = parse.new_completed_energy(fixtures.HISTORY, set(), since="2026-11-20T00:00:00-05:00")
    assert ids == ["session-a"] and wh == 41234.5


def test_live_session() -> None:
    ids = {fixtures.STATION_UID}
    s = parse.live_session([fixtures.live(wh=1500)], ids)
    assert s["open"] and s["power_w"] == 7680 and s["voltage"] == 240.0 and s["energy_kwh"] == 1.5
    # Null amperage and voltage when nothing flows.
    raw = {**fixtures.live(state="NotCharging"), "amperage": None, "voltage": None}
    assert parse.live_session([raw], ids)["power_w"] == 0
    # An open session wins over a newer ended one; sessions of other stations are ignored.
    ended = fixtures.live(state="Completed", start="2026-11-23T19:00:00-05:00", sid="old")
    other = {**fixtures.live(sid="other"), "station": {"id": "public-station"}}
    assert parse.live_session([ended, fixtures.live(), other], ids)["id"] == "live-1"
    assert parse.live_session([other], ids) is None


def test_has_session_started() -> None:
    assert parse.has_session_started(fixtures.HISTORY, "2026-11-20T23:02:00+00:00")  # 18:02 EST, within 5 min
    assert not parse.has_session_started(fixtures.HISTORY, "2026-11-22T19:00:00-05:00")
    assert not parse.has_session_started(fixtures.HISTORY, None)


def test_legacy_count_and_restricted_access() -> None:
    assert parse.legacy_count({"legacyHomeStations": [{}, {}]}) == 2 and parse.legacy_count(None) == 0
    state = parse.station_state(parse.stations(fixtures.HOME_STATIONS)[0])
    assert state["restricted_access"] is False and fixtures.STATION_UID in state["ids"]
