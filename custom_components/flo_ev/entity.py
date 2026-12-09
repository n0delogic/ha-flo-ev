"""Base entity for FLO home stations."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import FloCoordinator, StationData


class FloEntity(CoordinatorEntity[FloCoordinator]):
    """An entity tied to one home station."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: FloCoordinator, uid: str, key: str) -> None:
        super().__init__(coordinator)
        self._uid = uid
        self._attr_translation_key = key
        self._attr_unique_id = f"{uid}_{key}"
        state = coordinator.data[uid].state
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, uid)},
            manufacturer=MANUFACTURER,
            name=state["name"],
            model=state["model"],
            serial_number=state["serial"],
            sw_version=state["firmware"],
        )

    @property
    def station(self) -> StationData | None:
        return (self.coordinator.data or {}).get(self._uid)

    @property
    def available(self) -> bool:
        return super().available and self.station is not None
