"""Fixtures for the FLO EV Charging tests."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.flo_ev.const import CONF_REFRESH_TOKEN, DOMAIN

from . import fixtures


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def mock_api() -> Generator[AsyncMock]:
    """A FloApi whose calls answer with the anonymized fixtures."""
    with (
        patch("custom_components.flo_ev.FloApi", autospec=True) as cls,
        patch("custom_components.flo_ev.config_flow.FloApi", new=cls),
    ):
        api = cls.return_value
        api.authenticate.return_value = None
        api.home_stations.return_value = fixtures.stations()
        api.user_sessions.return_value = []
        api.set_configuration.return_value = None
        api.session_history.return_value = fixtures.HISTORY
        api.energy_rate.return_value = fixtures.ENERGY_RATE
        api.start_charging.return_value = None
        api.stop_charging.return_value = None
        yield api


@pytest.fixture
def config_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="user@example.com",
        unique_id="user@example.com",
        data={CONF_EMAIL: "user@example.com", CONF_PASSWORD: "secret", CONF_REFRESH_TOKEN: "refresh"},
    )
