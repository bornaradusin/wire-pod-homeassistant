"""Notify entities: message and announce on the robot."""

from __future__ import annotations

from homeassistant.components.notify import NotifyEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import WirePodError
from .const import DOMAIN
from .coordinator import WirePodConfigEntry, WirePodCoordinator
from .entity import WirePodEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WirePodConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add message and announce entities for every robot."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def add_new() -> None:
        new = [s for s in coordinator.data.robots if s not in known]
        known.update(new)
        async_add_entities(
            WirePodNotify(coordinator, serial, kind)
            for serial in new
            for kind in ("message", "announcement")
        )

    add_new()
    entry.async_on_unload(coordinator.async_add_listener(add_new))


class WirePodNotify(WirePodEntity, NotifyEntity):
    """Sends text to the robot."""

    def __init__(self, coordinator: WirePodCoordinator, serial: str, kind: str) -> None:
        """Set up the entity."""
        super().__init__(coordinator, serial, kind)
        self._kind = kind
        if kind == "announcement":
            # unique id stays "<serial>_announcement" (1.1.0); shown as "Announce"
            self._attr_translation_key = "announce"

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        """Send the text (with the title in front, if there is one)."""
        text = f"{title}. {message}" if title else message
        try:
            if self._kind == "announcement":
                await self.coordinator.client.announce(self.serial, text, False)
            else:
                await self.coordinator.client.message(self.serial, text)
        except WirePodError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="send_failed",
                translation_placeholders={"error": str(err)},
            ) from err
