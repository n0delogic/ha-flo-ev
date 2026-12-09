"""Start and stop buttons of a FLO home station."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import FloApi, FloError
from .const import COMMAND_REFRESH_DELAY, DOMAIN
from .coordinator import FloConfigEntry, FloCoordinator
from .entity import FloEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class FloButtonDescription(ButtonEntityDescription):
    press: Callable[[FloApi, str, str], Awaitable[None]]


BUTTONS: tuple[FloButtonDescription, ...] = (
    FloButtonDescription(key="start_charging", press=lambda api, uid, evse: api.start_charging(uid, evse)),
    FloButtonDescription(key="stop_charging", press=lambda api, uid, evse: api.stop_charging(uid, evse)),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: FloConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        FloButton(coordinator, uid, d)
        for uid, data in coordinator.data.items()
        if data.state["can_start_stop"]
        for d in BUTTONS
    )


class FloButton(FloEntity, ButtonEntity):
    entity_description: FloButtonDescription

    def __init__(self, coordinator: FloCoordinator, uid: str, description: FloButtonDescription) -> None:
        super().__init__(coordinator, uid, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        station = self.station
        if station is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="station_unavailable")
        try:
            await self.entity_description.press(self.coordinator.api, self._uid, station.state["evse_id"])
        except FloError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        # Give the cloud a moment to reach the station, then read the new state and the history.
        await asyncio.sleep(COMMAND_REFRESH_DELAY)
        self.coordinator.force_history = True
        await self.coordinator.async_request_refresh()
