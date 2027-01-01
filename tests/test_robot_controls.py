"""Command buttons, camera, volume, eye colour and lifetime statistics."""

from __future__ import annotations

from copy import deepcopy
from unittest.mock import MagicMock

import pytest

from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, SERVICE_PRESS
from homeassistant.components.camera import async_get_image
from homeassistant.components.number import (
    ATTR_VALUE,
    DOMAIN as NUMBER_DOMAIN,
    SERVICE_SET_VALUE,
)
from homeassistant.components.select import (
    ATTR_OPTION,
    DOMAIN as SELECT_DOMAIN,
    SERVICE_SELECT_OPTION,
)
from homeassistant.const import ATTR_ENTITY_ID, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.wallyos.api import WirePodError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import SERIAL, settings, state

PREFIX = "vector_a1b2"
BUTTONS = {
    "explore": "explore",
    "dance": "dance",
    "fetch_cube": "fetch_cube",
    "go_to_charger": "go_home",
    "go_to_sleep": "sleep",
    "listen": "listen",
}


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def press(hass: HomeAssistant, name: str) -> None:
    await hass.services.async_call(
        BUTTON_DOMAIN,
        SERVICE_PRESS,
        {ATTR_ENTITY_ID: f"button.{PREFIX}_{name}"},
        blocking=True,
    )


async def test_buttons(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Each button sends its command; a refusal is shown."""
    await setup(hass, config_entry)
    for name, command in BUTTONS.items():
        await press(hass, name)
        mock_client.command.assert_awaited_with(SERIAL, command)
    mock_client.command.side_effect = WirePodError("he is in Deep sleep")
    with pytest.raises(HomeAssistantError, match="Deep sleep"):
        await press(hass, "dance")


async def test_offline(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """While he is off the buttons are unavailable and the statistics stay."""
    off = state()
    off[SERIAL]["online"] = False
    mock_client.state.side_effect = lambda: off
    await setup(hass, config_entry)
    assert hass.states.get(f"button.{PREFIX}_dance").state == STATE_UNAVAILABLE
    assert hass.states.get(f"sensor.{PREFIX}_distance_driven").state == "2500.5"


async def test_volume_and_eyes(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Volume and eye colour show what wire-pod has and are saved through it."""
    await setup(hass, config_entry)
    volume, eyes = f"number.{PREFIX}_volume", f"select.{PREFIX}_eye_colour"
    assert float(hass.states.get(volume).state) == 3
    assert hass.states.get(eyes).state == "teal"
    assert hass.states.get(eyes).attributes["options"] == ["teal", "orange", "lime"]

    new = settings()
    new["basics"]["volume"] = 1
    mock_client.set_settings.return_value = new
    await hass.services.async_call(
        NUMBER_DOMAIN,
        SERVICE_SET_VALUE,
        {ATTR_ENTITY_ID: volume, ATTR_VALUE: 1},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_with(SERIAL, volume=1)
    assert float(hass.states.get(volume).state) == 1

    new = settings()
    new["basics"]["eye_color"] = "custom"
    mock_client.set_settings.return_value = new
    await hass.services.async_call(
        SELECT_DOMAIN,
        SERVICE_SELECT_OPTION,
        {ATTR_ENTITY_ID: eyes, ATTR_OPTION: "lime"},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_with(SERIAL, eye_color="lime")
    assert hass.states.get(eyes).state == "custom"
    # choosing the custom colour he already has changes nothing
    mock_client.set_settings.reset_mock()
    await hass.services.async_call(
        SELECT_DOMAIN,
        SERVICE_SELECT_OPTION,
        {ATTR_ENTITY_ID: eyes, ATTR_OPTION: "custom"},
        blocking=True,
    )
    mock_client.set_settings.assert_not_awaited()


async def test_statistics(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Statistics he reports get a sensor and survive a failed read."""
    await setup(hass, config_entry)
    assert float(hass.states.get(f"sensor.{PREFIX}_time_switched_on").state) == 2
    assert float(hass.states.get(f"sensor.{PREFIX}_time_petted").state) == 10
    assert hass.states.get(f"sensor.{PREFIX}_wake_word_reactions") is None
    mock_client.stats.side_effect = WirePodError("timeout")
    await config_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(f"sensor.{PREFIX}_distance_driven").state == "2500.5"


async def test_camera(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """The camera is off until somebody enables it, and then gives a picture."""
    await setup(hass, config_entry)
    camera = f"camera.{PREFIX}_camera"
    assert hass.states.get(camera) is None
    er.async_get(hass).async_update_entity(camera, disabled_by=None)
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    mock_client.camera.assert_not_awaited()
    assert (await async_get_image(hass, camera)).content == b"jpeg"
    mock_client.camera.side_effect = WirePodError("camera did not provide a frame")
    with pytest.raises(HomeAssistantError):
        await async_get_image(hass, camera)


async def test_older_wirepod(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """A wire-pod without these gets none of the entities and isn't asked for them."""
    old = settings()
    del old["basics"], old["commands"]
    mock_client.settings.side_effect = lambda serial: deepcopy(old)
    await setup(hass, config_entry)
    ent_reg = er.async_get(hass)
    for entity_id in (
        *(f"button.{PREFIX}_{name}" for name in BUTTONS),
        f"camera.{PREFIX}_camera",
        f"number.{PREFIX}_volume",
        f"select.{PREFIX}_eye_colour",
        f"sensor.{PREFIX}_distance_driven",
    ):
        assert ent_reg.async_get(entity_id) is None, entity_id
    mock_client.stats.assert_not_awaited()
    assert hass.states.get(f"button.{PREFIX}_restart") is not None
