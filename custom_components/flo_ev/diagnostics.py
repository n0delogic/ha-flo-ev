"""Diagnostics with personal data removed."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant

from .const import CONF_REFRESH_TOKEN
from .coordinator import FloConfigEntry

TO_REDACT = {
    CONF_EMAIL,
    CONF_PASSWORD,
    CONF_REFRESH_TOKEN,
    "uid",
    "ids",
    "id",
    "serial",
    "name",
    "nickname",
    "chargingStationUid",
    "chargingStationId",
    "physicalReference",
    "serialNumber",
    "address",
    "latitude",
    "longitude",
    "email",
}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: FloConfigEntry) -> dict[str, Any]:
    coordinator = entry.runtime_data
    stations = [async_redact_data(asdict(data), TO_REDACT) for data in (coordinator.data or {}).values()]
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "stations": stations,
        "raw": async_redact_data(coordinator.raw, TO_REDACT),
    }
