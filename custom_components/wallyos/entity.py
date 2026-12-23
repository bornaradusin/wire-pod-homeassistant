"""Base entity: one device per robot."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import WirePodCoordinator


class WirePodEntity(CoordinatorEntity[WirePodCoordinator]):
    """An entity that belongs to one robot."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: WirePodCoordinator, serial: str, key: str) -> None:
        """Set up the entity."""
        super().__init__(coordinator)
        self.serial = serial
        self._attr_unique_id = f"{serial}_{key}"
        self._attr_translation_key = key
        robot = coordinator.data.robots.get(serial, {})
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, serial)},
            name=robot.get("name") or f"Vector {serial[-4:].upper()}",
            manufacturer="Anki / Digital Dream Labs",
            model="Vector",
            serial_number=serial,
            sw_version=robot.get("version") or None,
            configuration_url=coordinator.robot_page(serial),
        )

    @property
    def robot(self) -> dict[str, Any]:
        """The robot as wire-pod lists it."""
        return self.coordinator.data.robots.get(self.serial, {})

    @property
    def robot_state(self) -> dict[str, Any]:
        """The robot's sensor state."""
        return self.coordinator.data.state.get(self.serial, {})

    @property
    def available(self) -> bool:
        """Available while wire-pod answers and knows the robot."""
        return super().available and self.serial in self.coordinator.data.robots
