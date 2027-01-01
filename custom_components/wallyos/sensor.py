"""Battery, temperature and lifetime sensors."""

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
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfLength,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import WirePodConfigEntry, WirePodCoordinator
from .entity import WirePodEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class WirePodSensorDescription(SensorEntityDescription):
    """A robot sensor."""

    value: Callable[[dict[str, Any]], Any]
    # added only once the robot has reported it (not every robot has it)
    only_when_reported: bool = False
    # no value while the robot is online shows as unknown, not unavailable (a full battery has no percentage)
    unknown_when_missing: bool = False


def _battery_status(state: dict[str, Any]) -> str | None:
    """Full, charging, low or normal, from the battery check wire-pod already makes.

    A full battery is switched off on the charger, so there is no percentage then (wire-pod sends
    battery_full and no battery_percent).
    """
    if state.get("battery_full"):
        return "full"
    if state.get("charging"):
        return "charging"
    if state.get("battery_low"):
        return "low"
    if state.get("battery_percent") is not None:
        return "normal"
    return None


SENSORS = (
    WirePodSensorDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda s: s.get("battery_percent"),
        unknown_when_missing=True,
    ),
    WirePodSensorDescription(
        key="battery_status",
        translation_key="battery_status",
        device_class=SensorDeviceClass.ENUM,
        options=["full", "charging", "normal", "low"],
        value=_battery_status,
    ),
    WirePodSensorDescription(
        key="battery_voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value=lambda s: s.get("battery_volts"),
        unknown_when_missing=True,
    ),
    WirePodSensorDescription(
        key="battery_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value=lambda s: s.get("temperature_c"),
    ),
    WirePodSensorDescription(
        key="cpu_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value=lambda s: s.get("cpu_temperature_c"),
    ),
    WirePodSensorDescription(
        key="head_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value=lambda s: s.get("head_temperature_c"),
        only_when_reported=True,
    ),
)


# lifetime statistics; the key is the one in wire-pod's answer
STATS = (
    SensorEntityDescription(
        key="time_on_s",
        translation_key="time_on",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.DAYS,
        suggested_display_precision=1,
    ),
    SensorEntityDescription(
        key="petted_s",
        translation_key="petted",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.MINUTES,
        suggested_display_precision=0,
    ),
    SensorEntityDescription(
        key="distance_m",
        translation_key="distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        suggested_display_precision=0,
    ),
    SensorEntityDescription(key="wake_words", translation_key="wake_words"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WirePodConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add sensors for every robot, now and when new robots appear."""
    coordinator = entry.runtime_data
    known: set[tuple[str, str]] = set()

    @callback
    def add_new() -> None:
        new: list[SensorEntity] = []
        for serial in coordinator.data.robots:
            state = coordinator.data.state.get(serial, {})
            for d in SENSORS:
                if (serial, d.key) in known:
                    continue
                if d.only_when_reported and d.value(state) is None:
                    continue
                known.add((serial, d.key))
                new.append(WirePodSensor(coordinator, serial, d))
            stats = coordinator.data.stats.get(serial, {})
            for stat in STATS:
                if (serial, stat.key) in known or stats.get(stat.key) is None:
                    continue
                known.add((serial, stat.key))
                new.append(StatSensor(coordinator, serial, stat))
        if new:
            async_add_entities(new)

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
            and (
                self.entity_description.unknown_when_missing
                or self.entity_description.value(self.robot_state) is not None
            )
        )

    @property
    def native_value(self) -> Any:
        """The value."""
        return self.entity_description.value(self.robot_state)


class StatSensor(WirePodEntity, SensorEntity):
    """A lifetime statistic. It stays readable while the robot is off."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(
        self,
        coordinator: WirePodCoordinator,
        serial: str,
        description: SensorEntityDescription,
    ) -> None:
        """Set up the sensor."""
        super().__init__(coordinator, serial, description.translation_key or "")
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        """The value."""
        return self.coordinator.data.stats.get(self.serial, {}).get(
            self.entity_description.key
        )
