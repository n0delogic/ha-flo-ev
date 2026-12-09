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
    assert round(wh, 1) == 79999.9 and ids == ["session-a", "session-b"]
    assert parse.new_completed_energy(fixtures.HISTORY, set(ids)) == (0.0, [])
