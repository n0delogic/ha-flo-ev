"""Setup, entities, buttons and error handling."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.flo_ev.api import FloAuthError, FloError
from custom_components.flo_ev.const import ACTIVE_SCAN_INTERVAL, HISTORY_INTERVAL, SCAN_INTERVAL

from . import fixtures


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    with patch("custom_components.flo_ev.button.COMMAND_REFRESH_DELAY", 0):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()


async def _tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory, delta) -> None:
    freezer.tick(delta)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def _entity(hass: HomeAssistant, domain: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(domain, "flo_ev", f"{fixtures.STATION_UID}_{key}")
    assert entity_id, key
    return entity_id


async def test_setup_creates_entities(hass: HomeAssistant, mock_api: AsyncMock, config_entry: MockConfigEntry) -> None:
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED
    state = lambda d, k: hass.states.get(_entity(hass, d, k))
    assert state("sensor", "status").state == "available"
    assert state("sensor", "last_session_energy").state == "41.23"
    assert state("sensor", "last_session_energy").attributes["duration_min"] == 750
    assert state("sensor", "last_session_cost").state == "4.54"
    assert state("sensor", "energy_31d").state == "450.0"
    assert state("sensor", "cost_12m").state == "600.5"
    assert state("sensor", "lifetime_energy").state == "80.0"
    assert state("sensor", "energy_rate").state == "0.11"
    assert state("sensor", "max_current").state == "48"
    assert state("binary_sensor", "online").state == "on"
    assert state("binary_sensor", "plugged_in").state == "off"
    assert state("binary_sensor", "charging").state == "off"
    assert state("button", "start_charging") is not None and state("button", "stop_charging") is not None
    assert hass.states.get(_entity(hass, "sensor", "status")).name == "Garage Status"


async def test_buttons_send_commands(hass: HomeAssistant, mock_api: AsyncMock, config_entry: MockConfigEntry) -> None:
    await _setup(hass, config_entry)
    with patch("custom_components.flo_ev.button.COMMAND_REFRESH_DELAY", 0):
        await hass.services.async_call(
            "button", "press", {"entity_id": _entity(hass, "button", "start_charging")}, blocking=True
        )
        await hass.services.async_call(
            "button", "press", {"entity_id": _entity(hass, "button", "stop_charging")}, blocking=True
        )
    mock_api.start_charging.assert_awaited_once_with(fixtures.STATION_UID, "1")
    mock_api.stop_charging.assert_awaited_once_with(fixtures.STATION_UID)


async def test_charging_then_finished_counts_energy_once(
    hass: HomeAssistant, mock_api: AsyncMock, config_entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-11-22T23:30:00+00:00")
    await _setup(hass, config_entry)
    value = lambda d, k: hass.states.get(_entity(hass, d, k)).state
    assert value("sensor", "lifetime_energy") == "80.0"  # first run: the history is the starting total
    assert value("sensor", "power") == "0.0"

    # Charging: live values, and the lifetime total grows with the session.
    mock_api.home_stations.return_value = fixtures.stations("Charging")
    mock_api.user_sessions.return_value = [fixtures.live(wh=10000)]
    await _tick(hass, freezer, SCAN_INTERVAL)
    assert value("binary_sensor", "charging") == "on" and value("sensor", "status") == "charging"
    assert value("sensor", "power") == "7.68" and value("sensor", "current") == "32.0"
    assert value("sensor", "voltage") == "240.0" and value("sensor", "session_energy") == "10.0"
    assert value("sensor", "lifetime_energy") == "90.0"
    assert config_entry.runtime_data.update_interval == ACTIVE_SCAN_INTERVAL
    mock_api.user_sessions.return_value = [fixtures.live(wh=39000)]
    await _tick(hass, freezer, ACTIVE_SCAN_INTERVAL)
    assert value("sensor", "lifetime_energy") == "119.0"

    # The session ends before FLO lists it in the history: the total holds, it never steps back.
    mock_api.home_stations.return_value = fixtures.stations("Finishing")
    mock_api.user_sessions.return_value = [fixtures.live(state="Completed", wh=39500)]
    await _tick(hass, freezer, ACTIVE_SCAN_INTERVAL)
    assert value("sensor", "power") == "0.0"
    assert value("sensor", "lifetime_energy") == "119.0"
    assert config_entry.runtime_data.update_interval == SCAN_INTERVAL

    # The history lists it (another id than the live list): its final energy replaces the live one, once.
    mock_api.session_history.return_value = {
        **fixtures.HISTORY,
        "sessions": [
            {
                "uid": "session-c",
                "startDate": "2026-11-22T19:00:00-05:00",
                "endDate": "2026-11-23T06:00:00-05:00",
                "energyTransferredWh": 40000,
                "energyCost": 4.4,
                "energyRate": 0.11,
            },
            *fixtures.HISTORY["sessions"][:2],
        ],
    }
    await _tick(hass, freezer, HISTORY_INTERVAL)
    assert value("sensor", "last_session_energy") == "40.0"
    assert value("sensor", "lifetime_energy") == "120.0"
    await _tick(hass, freezer, HISTORY_INTERVAL)
    assert value("sensor", "lifetime_energy") == "120.0"


async def test_upgrade_does_not_count_older_history_pages(
    hass: HomeAssistant, mock_api: AsyncMock, config_entry: MockConfigEntry, hass_storage: dict
) -> None:
    # Store written by 0.1 (no "since"): pages added by the paging must not jump the total.
    hass_storage[f"flo_ev.{config_entry.entry_id}"] = {
        "version": 1,
        "key": f"flo_ev.{config_entry.entry_id}",
        "data": {"stations": {fixtures.STATION_UID: {"wh": 41234.5, "seen": ["session-a"]}}},
    }
    await _setup(hass, config_entry)
    assert hass.states.get(_entity(hass, "sensor", "lifetime_energy")).state == "41.234"


async def test_restricted_access_switch(
    hass: HomeAssistant, mock_api: AsyncMock, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    entity_id = _entity(hass, "switch", "restricted_access")
    assert hass.states.get(entity_id).state == "off"
    updated = fixtures.stations()
    updated["ocpiHomeStations"][0]["stationPreferences"]["configurations"]["restrictedAccess"]["value"] = True
    mock_api.home_stations.return_value = updated  # what FLO answers once the change is saved
    await hass.services.async_call("switch", "turn_on", {"entity_id": entity_id}, blocking=True)
    uid, body = mock_api.set_configuration.await_args.args
    assert uid == fixtures.STATION_UID
    assert body["restrictedAccess"] == {"value": True, "version": "1.0.0"}
    assert body["timezone"] == {"value": "America/Toronto", "version": "1.0.0"}  # the rest is sent back as is
    assert hass.states.get(entity_id).state == "on"


async def test_legacy_station_repair_issue(
    hass: HomeAssistant, mock_api: AsyncMock, config_entry: MockConfigEntry
) -> None:
    mock_api.home_stations.return_value = {**fixtures.stations(), "legacyHomeStations": [{"information": {"id": "x"}}]}
    await _setup(hass, config_entry)
    issue_id = config_entry.runtime_data.legacy_issue_id
    assert ir.async_get(hass).async_get_issue("flo_ev", issue_id)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert ir.async_get(hass).async_get_issue("flo_ev", issue_id) is None


async def test_cloud_error_makes_entities_unavailable(
    hass: HomeAssistant, mock_api: AsyncMock, config_entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    await _setup(hass, config_entry)
    mock_api.home_stations.side_effect = FloError("down")
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(_entity(hass, "sensor", "status")).state == "unavailable"


async def test_auth_error_starts_reauth(
    hass: HomeAssistant, mock_api: AsyncMock, config_entry: MockConfigEntry
) -> None:
    mock_api.home_stations.side_effect = FloAuthError("expired")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert any(f["context"]["source"] == "reauth" for f in flows)


async def test_unload(hass: HomeAssistant, mock_api: AsyncMock, config_entry: MockConfigEntry) -> None:
    await _setup(hass, config_entry)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED
