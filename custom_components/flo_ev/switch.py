"""Restricted access switch of a FLO home station.

Same behaviour as the FLO app (and jfchenier/ha-flo-ev, MIT, Copyright (c) 2026 Jean-Francois Chenier):
the whole configuration is sent back with only restrictedAccess.value changed.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import FloError
from .const import DOMAIN
from .coordinator import FloConfigEntry, FloCoordinator
from .entity import FloEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: FloConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    # The app only offers the setting when the station reports it.
    async_add_entities(
        FloRestrictedAccessSwitch(coordinator, uid)
        for uid, data in coordinator.data.items()
        if isinstance(data.config.get("restrictedAccess"), dict)
    )


class FloRestrictedAccessSwitch(FloEntity, SwitchEntity):
    """When on, a session only starts once approved in the FLO app (or with the start button)."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: FloCoordinator, uid: str) -> None:
        super().__init__(coordinator, uid, "restricted_access")

    @property
    def is_on(self) -> bool | None:
        value = (self.station.config.get("restrictedAccess") or {}) if self.station else {}
        return value.get("value") if isinstance(value, dict) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)

    async def _set(self, enable: bool) -> None:
        station = self.station
        if station is None or not isinstance(station.config.get("restrictedAccess"), dict):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="station_unavailable")
        configurations = {**station.config, "restrictedAccess": {**station.config["restrictedAccess"], "value": enable}}
        try:
            await self.coordinator.api.set_configuration(self._uid, configurations)
        except FloError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        station.config = configurations
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()
