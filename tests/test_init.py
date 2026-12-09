"""Setup, entities, buttons and error handling."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.flo_ev.api import FloAuthError, FloError
from custom_components.flo_ev.const import SCAN_INTERVAL

from . import fixtures


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    with patch("custom_components.flo_ev.button.COMMAND_REFRESH_DELAY", 0):
        assert await hass.config_entries.async_setup(entry.entry_id)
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
    mock_api.stop_charging.assert_awaited_once_with(fixtures.STATION_UID, "1")


async def test_charging_then_finished_counts_energy_once(
    hass: HomeAssistant, mock_api: AsyncMock, config_entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    await _setup(hass, config_entry)
    mock_api.home_stations.return_value = fixtures.stations("Charging")
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(_entity(hass, "binary_sensor", "charging")).state == "on"
    assert hass.states.get(_entity(hass, "sensor", "status")).state == "charging"
    # The session ends: history is read again right away, the new session is added to the lifetime total.
    history = {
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
    mock_api.session_history.return_value = history
    mock_api.home_stations.return_value = fixtures.stations("Finishing")
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(_entity(hass, "sensor", "last_session_energy")).state == "40.0"
    assert hass.states.get(_entity(hass, "sensor", "lifetime_energy")).state == "120.0"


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
