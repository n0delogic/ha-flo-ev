"""Config flow."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.flo_ev.api import FloAuthError, FloError
from custom_components.flo_ev.const import DOMAIN

USER = {CONF_EMAIL: "User@Example.com ", CONF_PASSWORD: "secret"}


async def test_user_flow(hass: HomeAssistant, mock_api: AsyncMock) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "User@Example.com"
    assert result["result"].unique_id == "user@example.com"
    assert result["data"][CONF_PASSWORD] == "secret"


@pytest.mark.parametrize(
    ("error", "key"), [(FloAuthError, "invalid_auth"), (FloError, "cannot_connect"), (RuntimeError, "unknown")]
)
async def test_user_flow_errors(hass: HomeAssistant, mock_api: AsyncMock, error: type[Exception], key: str) -> None:
    mock_api.authenticate.side_effect = error("boom")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": key}
    # Recovers once FLO accepts the sign-in.
    mock_api.authenticate.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_no_station(hass: HomeAssistant, mock_api: AsyncMock) -> None:
    mock_api.home_stations.return_value = {"ocpiHomeStations": []}
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "no_stations"


async def test_user_flow_already_configured(
    hass: HomeAssistant, mock_api: AsyncMock, config_entry: MockConfigEntry
) -> None:
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"


async def test_reauth(hass: HomeAssistant, mock_api: AsyncMock, config_entry: MockConfigEntry) -> None:
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "reauth_confirm"
    mock_api.authenticate.side_effect = FloAuthError("no")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PASSWORD: "wrong"})
    assert result["errors"] == {"base": "invalid_auth"}
    mock_api.authenticate.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PASSWORD: "new"})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_PASSWORD] == "new"
