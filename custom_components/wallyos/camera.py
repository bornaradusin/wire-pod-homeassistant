"""His camera. It is on only while somebody looks."""

from __future__ import annotations

from typing import Any

from homeassistant.components.camera import Camera
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import WirePodError
from .coordinator import WirePodConfigEntry, WirePodCoordinator
from .entity import SettingCheck, WirePodSettingEntity, async_setup_setting_entities

PARALLEL_UPDATES = 1


def _has_camera(settings: dict[str, Any]) -> bool:
    # every wire-pod that lists commands also has the camera
    return bool(settings.get("commands"))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WirePodConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the camera for every robot."""
    async_setup_setting_entities(
        entry, async_add_entities, {"camera": (_has_camera, RobotCamera)}
    )


class RobotCamera(WirePodSettingEntity, Camera):
    """Pictures from the robot's camera.

    Off by default: a dashboard that shows it switches his camera on again and again.
    """

    _attr_entity_category = None
    _attr_entity_registry_enabled_default = False

    def __init__(
        self,
        coordinator: WirePodCoordinator,
        serial: str,
        key: str,
        has_setting: SettingCheck,
    ) -> None:
        """Set up the camera."""
        WirePodSettingEntity.__init__(self, coordinator, serial, key, has_setting)
        Camera.__init__(self)

    @property
    def available(self) -> bool:
        """Available while the robot is online."""
        return super().available and bool(self.robot_state.get("online"))

    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        """One picture."""
        try:
            return await self.coordinator.client.camera(self.serial)
        except WirePodError:
            return None
