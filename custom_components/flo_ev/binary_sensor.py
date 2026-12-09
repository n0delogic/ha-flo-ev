"""Binary sensors of a FLO home station."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import FloConfigEntry, FloCoordinator, StationData
from .entity import FloEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class FloBinaryDescription(BinarySensorEntityDescription):
    value: Callable[[StationData], bool]


BINARY_SENSORS: tuple[FloBinaryDescription, ...] = (
    FloBinaryDescription(
        key="online",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d: d.state["online"],
    ),
    FloBinaryDescription(
        key="plugged_in", device_class=BinarySensorDeviceClass.PLUG, value=lambda d: d.state["plugged_in"]
    ),
    FloBinaryDescription(
        key="charging", device_class=BinarySensorDeviceClass.BATTERY_CHARGING, value=lambda d: d.state["charging"]
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: FloConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(FloBinarySensor(coordinator, uid, d) for uid in coordinator.data for d in BINARY_SENSORS)


class FloBinarySensor(FloEntity, BinarySensorEntity):
    entity_description: FloBinaryDescription

    def __init__(self, coordinator: FloCoordinator, uid: str, description: FloBinaryDescription) -> None:
        super().__init__(coordinator, uid, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value(self.station) if self.station else None
