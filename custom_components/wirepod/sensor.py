"""Battery, voltage and temperature sensors."""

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
from homeassistant.const import PERCENTAGE, UnitOfElectricPotential, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import WirePodConfigEntry, WirePodCoordinator
from .entity import WirePodEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class WirePodSensorDescription(SensorEntityDescription):
    """A robot sensor."""

    value: Callable[[dict[str, Any]], Any]


SENSORS = (
    WirePodSensorDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda s: s.get("battery_percent"),
    ),
    WirePodSensorDescription(
        key="battery_voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value=lambda s: s.get("battery_volts"),
    ),
    WirePodSensorDescription(
        key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value=lambda s: s.get("temperature_c"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WirePodConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add sensors for every robot, now and when new robots appear."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def add_new() -> None:
        new = [s for s in coordinator.data.robots if s not in known]
        known.update(new)
        async_add_entities(
            WirePodSensor(coordinator, serial, d) for serial in new for d in SENSORS
        )

    add_new()
    entry.async_on_unload(coordinator.async_add_listener(add_new))


class WirePodSensor(WirePodEntity, SensorEntity):
    """A robot sensor."""

    entity_description: WirePodSensorDescription

    def __init__(
        self,
        coordinator: WirePodCoordinator,
        serial: str,
        description: WirePodSensorDescription,
    ) -> None:
        """Set up the sensor."""
        super().__init__(coordinator, serial, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        """Available while the robot is online and reports this value."""
        return (
            super().available
            and bool(self.robot_state.get("online"))
            and self.entity_description.value(self.robot_state) is not None
        )

    @property
    def native_value(self) -> Any:
        """The value."""
        return self.entity_description.value(self.robot_state)
