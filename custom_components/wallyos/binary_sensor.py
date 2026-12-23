"""Charging, on charger, asleep, touched and picked-up sensors."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import WirePodConfigEntry, WirePodCoordinator
from .entity import WirePodEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class WirePodBinaryDescription(BinarySensorEntityDescription):
    """A robot on/off sensor; field is the key in wire-pod's state."""

    field: str


BINARY_SENSORS = (
    WirePodBinaryDescription(
        key="charging",
        field="charging",
        device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
    ),
    WirePodBinaryDescription(
        key="on_charger", field="on_charger", device_class=BinarySensorDeviceClass.PLUG
    ),
    WirePodBinaryDescription(key="asleep", field="asleep"),
    WirePodBinaryDescription(key="touched", field="touched"),
    WirePodBinaryDescription(
        key="picked_up", field="picked_up", device_class=BinarySensorDeviceClass.MOVING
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
            WirePodBinarySensor(coordinator, serial, d)
            for serial in new
            for d in BINARY_SENSORS
        )

    add_new()
    entry.async_on_unload(coordinator.async_add_listener(add_new))


class WirePodBinarySensor(WirePodEntity, BinarySensorEntity):
    """A robot on/off sensor."""

    entity_description: WirePodBinaryDescription

    def __init__(
        self,
        coordinator: WirePodCoordinator,
        serial: str,
        description: WirePodBinaryDescription,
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
            and self.robot_state.get(self.entity_description.field) is not None
        )

    @property
    def is_on(self) -> bool | None:
        """On or off."""
        value = self.robot_state.get(self.entity_description.field)
        return None if value is None else bool(value)
