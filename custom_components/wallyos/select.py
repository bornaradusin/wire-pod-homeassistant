"""Back-button option and back-light pack."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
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
    """Add the selects for every robot that has these settings."""
    coordinator = entry.runtime_data
    known: set[tuple[str, str]] = set()

    @callback
    def add_new() -> None:
        new: list[SelectEntity] = []
        for serial, settings in coordinator.data.settings.items():
            for key in ("back_button", "light_pack"):
                if (serial, key) in known or not settings.get(key, {}).get("options"):
                    continue
                known.add((serial, key))
                cls = BackButtonSelect if key == "back_button" else LightPackSelect
                new.append(cls(coordinator, serial, key))
        async_add_entities(new)

    add_new()
    entry.async_on_unload(coordinator.async_add_listener(add_new))


class _SettingSelect(WirePodEntity, SelectEntity):
    """A robot setting with a fixed list of choices."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: WirePodCoordinator, serial: str, key: str) -> None:
        """Set up the select."""
        super().__init__(coordinator, serial, key)
        self._key = key

    @property
    def _setting(self) -> dict[str, Any]:
        return self.coordinator.data.settings.get(self.serial, {}).get(self._key, {})

    @property
    def available(self) -> bool:
        """Available while wire-pod lists the setting for this robot."""
        return super().available and bool(self._setting.get("options"))

    async def _save(self, value: str) -> None:
        try:
            settings = await self.coordinator.client.set_settings(
                self.serial, **{self._key: value}
            )
        except WirePodError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="setting_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        if isinstance(settings, dict) and self._key in settings:
            self.coordinator.data.settings[self.serial] = settings
            self.coordinator.async_set_updated_data(self.coordinator.data)


class BackButtonSelect(_SettingSelect):
    """What a press on the back button does."""

    @property
    def options(self) -> list[str]:
        """The choices wire-pod offers for this robot."""
        return [o["id"] for o in self._setting.get("options", [])]

    @property
    def current_option(self) -> str | None:
        """The current choice."""
        return self._setting.get("value")

    async def async_select_option(self, option: str) -> None:
        """Change it."""
        await self._save(option)


class LightPackSelect(_SettingSelect):
    """The back-light pack; shown by name."""

    def _names(self) -> dict[str, str]:
        return {
            o["id"]: o.get("name") or o["id"] for o in self._setting.get("options", [])
        }

    @property
    def options(self) -> list[str]:
        """The pack names."""
        return list(self._names().values())

    @property
    def current_option(self) -> str | None:
        """The pack in use."""
        return self._names().get(self._setting.get("value", ""))

    async def async_select_option(self, option: str) -> None:
        """Use another pack."""
        pack = next((i for i, n in self._names().items() if n == option), option)
        await self._save(pack)
