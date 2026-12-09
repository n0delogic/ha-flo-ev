"""Sensors of a FLO home station."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import FloConfigEntry, FloCoordinator, StationData
from .entity import FloEntity
from .parse import STATUS_OPTIONS

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class FloSensorDescription(SensorEntityDescription):
    value: Callable[[StationData], Any]
    attributes: Callable[[StationData], dict[str, Any] | None] = lambda _: None
    monetary: bool = False
    per_kwh: bool = False


def _live(data: StationData, key: str, idle: Any) -> Any:
    """Live value of the open session; idle value when nothing is charging."""
    return data.session[key] if data.session and data.session["open"] else idle


def _last(key: str) -> Callable[[StationData], Any]:
    return lambda d: (d.last_session or {}).get(key)


SENSORS: tuple[FloSensorDescription, ...] = (
    FloSensorDescription(
        key="status",
        device_class=SensorDeviceClass.ENUM,
        options=STATUS_OPTIONS,
        value=lambda d: d.state["status"],
        attributes=lambda d: {"ocpi_status": d.state["raw_status"], "last_updated": d.state["last_updated"]},
    ),
    FloSensorDescription(
        key="power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_unit_of_measurement=UnitOfPower.KILO_WATT,
        suggested_display_precision=1,
        value=lambda d: _live(d, "power_w", 0),
    ),
    FloSensorDescription(
        key="current",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=1,
        value=lambda d: _live(d, "current", 0),
    ),
    FloSensorDescription(
        key="voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=0,
        value=lambda d: _live(d, "voltage", None) or None,
    ),
    FloSensorDescription(
        key="session_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value=lambda d: d.session["energy_kwh"] if d.session else None,
        attributes=lambda d: (
            {"session_state": d.session["state"], "start": d.session["start"], "open": d.session["open"]}
            if d.session
            else None
        ),
    ),
    FloSensorDescription(
        key="last_session_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value=_last("energy_kwh"),
        attributes=lambda d: (
            {
                "start": d.last_session.get("start"),
                "end": d.last_session.get("end"),
                "duration_min": d.last_session.get("duration_min"),
                "cost": d.last_session.get("cost"),
                "rate": d.last_session.get("rate"),
            }
            if d.last_session
            else None
        ),
    ),
    FloSensorDescription(
        key="last_session_cost",
        device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=2,
        monetary=True,
        value=_last("cost"),
    ),
    FloSensorDescription(
        key="energy_31d",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=0,
        value=lambda d: d.totals.get("energy_31d"),
    ),
    FloSensorDescription(
        key="cost_31d",
        device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=2,
        monetary=True,
        value=lambda d: d.totals.get("cost_31d"),
    ),
    FloSensorDescription(
        key="energy_12m",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=0,
        value=lambda d: d.totals.get("energy_12m"),
    ),
    FloSensorDescription(
        key="cost_12m",
        device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=2,
        monetary=True,
        value=lambda d: d.totals.get("cost_12m"),
    ),
    FloSensorDescription(
        key="lifetime_energy",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value=lambda d: d.lifetime_kwh,
    ),
    FloSensorDescription(
        key="energy_rate",
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=3,
        per_kwh=True,
        value=lambda d: d.rate,
    ),
    FloSensorDescription(
        key="max_current",
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d: d.state["max_current"],
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: FloConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(FloSensor(coordinator, uid, d) for uid in coordinator.data for d in SENSORS)


class FloSensor(FloEntity, SensorEntity):
    entity_description: FloSensorDescription

    def __init__(self, coordinator: FloCoordinator, uid: str, description: FloSensorDescription) -> None:
        super().__init__(coordinator, uid, description.key)
        self.entity_description = description
        currency = coordinator.hass.config.currency
        if description.monetary:
            self._attr_native_unit_of_measurement = currency
        elif description.per_kwh:
            self._attr_native_unit_of_measurement = f"{currency}/{UnitOfEnergy.KILO_WATT_HOUR}"

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.station) if self.station else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return self.entity_description.attributes(self.station) if self.station else None
