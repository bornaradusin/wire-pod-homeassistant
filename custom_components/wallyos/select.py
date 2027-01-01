"""Back button, back lights, scan lines, face overlay and eye colour."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import WirePodConfigEntry
from .entity import WirePodSettingEntity, async_setup_setting_entities, section

PARALLEL_UPDATES = 1

SCANLINE_LEVELS = ["off", "faint", "light", "normal"]


def _has_options(name: str):
    return lambda s: bool(section(s, name).get("options"))


def _has_scanlines(settings: dict[str, Any]) -> bool:
    return bool(section(settings, "face").get("scanlines_available"))


def _has_overlay(settings: dict[str, Any]) -> bool:
    face = section(settings, "face")
    return bool(face.get("overlay_available") and face.get("overlays"))


def _has_eye_colors(settings: dict[str, Any]) -> bool:
    basics = section(settings, "basics")
    return bool(basics.get("available") and basics.get("eye_colors"))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WirePodConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the selects for every robot that has these settings."""
    async_setup_setting_entities(
        entry,
        async_add_entities,
        {
            "back_button": (_has_options("back_button"), BackButtonSelect),
            "light_pack": (_has_options("light_pack"), LightPackSelect),
            "scanlines": (_has_scanlines, ScanlinesSelect),
            "face_overlay": (_has_overlay, FaceOverlaySelect),
            "eye_color": (_has_eye_colors, EyeColorSelect),
        },
    )


class BackButtonSelect(WirePodSettingEntity, SelectEntity):
    """What a press on the back button does."""

    @property
    def options(self) -> list[str]:
        """The choices wire-pod offers for this robot."""
        return [
            o["id"] for o in section(self.settings, "back_button").get("options", [])
        ]

    @property
    def current_option(self) -> str | None:
        """The current choice."""
        return section(self.settings, "back_button").get("value")

    async def async_select_option(self, option: str) -> None:
        """Change it."""
        await self.async_save(back_button=option)


class _NamedSelect(WirePodSettingEntity, SelectEntity):
    """A choice that wire-pod lists by id and name; shown by name."""

    def _names(self) -> dict[str, str]:
        raise NotImplementedError

    def _value(self) -> str:
        raise NotImplementedError

    async def _save_id(self, value: str) -> None:
        raise NotImplementedError

    @property
    def options(self) -> list[str]:
        """The names."""
        return list(self._names().values())

    @property
    def current_option(self) -> str | None:
        """The one in use."""
        return self._names().get(self._value())

    async def async_select_option(self, option: str) -> None:
        """Use another one."""
        await self._save_id(
            next((i for i, n in self._names().items() if n == option), option)
        )


class LightPackSelect(_NamedSelect):
    """The back-light pack."""

    def _names(self) -> dict[str, str]:
        return {
            o["id"]: o.get("name") or o["id"]
            for o in section(self.settings, "light_pack").get("options", [])
        }

    def _value(self) -> str:
        return section(self.settings, "light_pack").get("value", "")

    async def _save_id(self, value: str) -> None:
        await self.async_save(light_pack=value)


class ScanlinesSelect(WirePodSettingEntity, SelectEntity):
    """How strong the scan lines on his screen are."""

    _attr_options = SCANLINE_LEVELS

    @property
    def current_option(self) -> str | None:
        """The current level."""
        value = section(self.settings, "face").get("scanlines")
        return value if value in SCANLINE_LEVELS else None

    async def async_select_option(self, option: str) -> None:
        """Change it."""
        await self.async_save(scanlines=option)


class FaceOverlaySelect(_NamedSelect):
    """The picture inside his eyes; your own picture once it is uploaded on wire-pod."""

    def _names(self) -> dict[str, str]:
        face = section(self.settings, "face")
        return {
            o["id"]: o.get("name") or o["id"]
            for o in face.get("overlays", [])
            if o.get("id") != "custom"
            or face.get("custom_image")
            or face.get("overlay") == "custom"
        }

    def _value(self) -> str:
        return section(self.settings, "face").get("overlay", "")

    async def _save_id(self, value: str) -> None:
        await self.async_save(face_overlay=value)


class EyeColorSelect(WirePodSettingEntity, SelectEntity):
    """The colour of his eyes; "custom" shows only while wire-pod's page set one."""

    @property
    def options(self) -> list[str]:
        """The colours he comes with."""
        basics = section(self.settings, "basics")
        custom = ["custom"] if basics.get("eye_color") == "custom" else []
        return [*basics.get("eye_colors", []), *custom]

    @property
    def current_option(self) -> str | None:
        """The current colour."""
        return section(self.settings, "basics").get("eye_color") or None

    async def async_select_option(self, option: str) -> None:
        """Change it."""
        if option != self.current_option:
            await self.async_save(eye_color=option)
