"""Restart, power off, and the commands of wire-pod's robot page."""

from __future__ import annotations

from typing import Any

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import WirePodError
from .const import DOMAIN
from .coordinator import WirePodConfigEntry
from .entity import (
    SettingCheck,
    WirePodSettingEntity,
    async_setup_setting_entities,
    section,
)

PARALLEL_UPDATES = 1


# what he can be asked to do, as wire-pod names it
COMMANDS = ("explore", "dance", "fetch_cube", "go_home", "sleep", "listen")


def _takes(command: str) -> SettingCheck:
    return lambda settings: command in (settings.get("commands") or [])


def _has_power(settings: dict[str, Any]) -> bool:
    return bool(section(settings, "power").get("available"))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WirePodConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the buttons for every robot that has them."""
    async_setup_setting_entities(
        entry,
        async_add_entities,
        {
            "restart": (_has_power, PowerButton),
            "power_off": (_has_power, PowerButton),
            **{c: (_takes(c), CommandButton) for c in COMMANDS},
        },
    )


async def async_power(entity: WirePodSettingEntity, action: str) -> None:
    """Restart or power off the robot through wire-pod."""
    try:
        await entity.coordinator.client.power(entity.serial, action)
    except WirePodError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="power_failed",
            translation_placeholders={"error": str(err)},
        ) from err


class PowerButton(WirePodSettingEntity, ButtonEntity):
    """Restart or power off. After powering off, his back button turns him on."""

    @property
    def device_class(self) -> ButtonDeviceClass | None:
        """Restart has its own device class."""
        return ButtonDeviceClass.RESTART if self._action == "restart" else None

    @property
    def _action(self) -> str:
        return self._attr_translation_key or ""

    async def async_press(self) -> None:
        """Send it."""
        await async_power(self, self._action)


class CommandButton(WirePodSettingEntity, ButtonEntity):
    """The same as asking him out loud."""

    _attr_entity_category = None

    @property
    def available(self) -> bool:
        """Available while the robot is online."""
        return super().available and bool(self.robot_state.get("online"))

    async def async_press(self) -> None:
        """Ask him."""
        try:
            await self.coordinator.client.command(
                self.serial, self._attr_translation_key or ""
            )
        except WirePodError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
