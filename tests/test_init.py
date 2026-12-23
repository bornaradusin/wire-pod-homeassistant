"""Setup, entities, actions and live events."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from homeassistant.components.notify import (
    ATTR_MESSAGE,
    DOMAIN as NOTIFY_DOMAIN,
    SERVICE_SEND_MESSAGE,
)
from homeassistant.components.select import (
    ATTR_OPTION,
    DOMAIN as SELECT_DOMAIN,
    SERVICE_SELECT_OPTION,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    ATTR_DEVICE_ID,
    ATTR_ENTITY_ID,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er

from custom_components.wallyos.api import WirePodAuthError, WirePodError
from custom_components.wallyos.const import DOMAIN, EVENT_BUTTON
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_mock_service,
)

from .conftest import SERIAL, SERVER_ID, robots, state

PREFIX = "vector_a1b2"


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_setup_and_entities(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Each robot gets its sensors, notify and select entities."""
    await setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get(f"sensor.{PREFIX}_battery").state == "80"
    assert hass.states.get(f"sensor.{PREFIX}_battery_voltage").state == "4.0"
    battery_temp = hass.states.get(f"sensor.{PREFIX}_battery_temperature")
    assert battery_temp.state == "41.0"
    assert battery_temp.attributes["friendly_name"] == "Vector-A1B2 Battery temperature"
    cpu_temp = hass.states.get(f"sensor.{PREFIX}_cpu_temperature")
    assert cpu_temp.state == "55.5"
    assert cpu_temp.attributes["unit_of_measurement"] == "°C"
    assert cpu_temp.attributes["device_class"] == "temperature"
    assert cpu_temp.attributes["state_class"] == "measurement"
    # no head temperature reported: no entity
    assert hass.states.get(f"sensor.{PREFIX}_head_temperature") is None
    assert hass.states.get(f"binary_sensor.{PREFIX}_charging").state == STATE_ON
    assert hass.states.get(f"binary_sensor.{PREFIX}_on_charger").state == STATE_ON
    assert hass.states.get(f"binary_sensor.{PREFIX}_asleep").state == STATE_OFF
    assert hass.states.get(f"binary_sensor.{PREFIX}_touched").state == STATE_OFF
    assert hass.states.get(f"binary_sensor.{PREFIX}_picked_up").state == STATE_OFF
    assert hass.states.get(f"notify.{PREFIX}_message") is not None
    assert hass.states.get(f"notify.{PREFIX}_announce") is not None
    assert hass.states.get(f"select.{PREFIX}_back_button").state == "listen"
    assert hass.states.get(f"select.{PREFIX}_back_lights").state == "Anki"
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, SERIAL), config_entry.entry_id
    )
    assert device.name == "Vector-A1B2"
    assert device.serial_number == SERIAL
    assert device.sw_version == "WallyOS 1.3.4"

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_setup_retry_when_unreachable(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """An unreachable wire-pod is retried later."""
    mock_client.info.side_effect = WirePodError("down")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_setup_bad_key_starts_reauth(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """A rejected key asks for a new one."""
    mock_client.info.side_effect = WirePodAuthError("no")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert any(f["context"]["source"] == "reauth" for f in flows)


async def test_notify(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Message and announce entities send text."""
    await setup(hass, config_entry)
    await hass.services.async_call(
        NOTIFY_DOMAIN,
        SERVICE_SEND_MESSAGE,
        {ATTR_ENTITY_ID: f"notify.{PREFIX}_message", ATTR_MESSAGE: "Test message"},
        blocking=True,
    )
    mock_client.message.assert_awaited_once_with(SERIAL, "Test message")
    await hass.services.async_call(
        NOTIFY_DOMAIN,
        SERVICE_SEND_MESSAGE,
        {
            ATTR_ENTITY_ID: f"notify.{PREFIX}_announce",
            ATTR_MESSAGE: "Dinner",
            "title": "Kitchen",
        },
        blocking=True,
    )
    mock_client.announce.assert_awaited_once_with(SERIAL, "Kitchen. Dinner", False)
    mock_client.message.side_effect = WirePodError("busy")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            NOTIFY_DOMAIN,
            SERVICE_SEND_MESSAGE,
            {ATTR_ENTITY_ID: f"notify.{PREFIX}_message", ATTR_MESSAGE: "x"},
            blocking=True,
        )


async def test_announce_action(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """wallyos.announce sends to the chosen robots, with urgent."""
    await setup(hass, config_entry)
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, SERIAL), config_entry.entry_id
    )
    await hass.services.async_call(
        DOMAIN,
        "announce",
        {ATTR_DEVICE_ID: device.id, "message": "Door open", "urgent": True},
        blocking=True,
    )
    mock_client.announce.assert_awaited_once_with(SERIAL, "Door open", True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "announce", {ATTR_DEVICE_ID: "nope", "message": "x"}, blocking=True
        )


async def test_selects(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Choosing a back-button option or a light pack changes it on wire-pod."""
    await setup(hass, config_entry)
    await hass.services.async_call(
        SELECT_DOMAIN,
        SERVICE_SELECT_OPTION,
        {ATTR_ENTITY_ID: f"select.{PREFIX}_back_button", ATTR_OPTION: "mute"},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_with(SERIAL, back_button="mute")
    await hass.services.async_call(
        SELECT_DOMAIN,
        SERVICE_SELECT_OPTION,
        {ATTR_ENTITY_ID: f"select.{PREFIX}_back_lights", ATTR_OPTION: "WireOS"},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_with(SERIAL, light_pack="wireos")
    mock_client.set_settings.side_effect = WirePodError("offline")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            SELECT_DOMAIN,
            SERVICE_SELECT_OPTION,
            {ATTR_ENTITY_ID: f"select.{PREFIX}_back_button", ATTR_OPTION: "listen"},
            blocking=True,
        )


async def test_live_state_and_offline(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Pushed state updates entities at once; offline robots' sensors go unavailable."""
    await setup(hass, config_entry)
    new = state()[SERIAL] | {"picked_up": True, "battery_percent": 55}
    await mock_client.events.queue.put(("state", {"serial": SERIAL, "state": new}))
    await hass.async_block_till_done()
    assert hass.states.get(f"binary_sensor.{PREFIX}_picked_up").state == STATE_ON
    assert hass.states.get(f"sensor.{PREFIX}_battery").state == "55"
    await mock_client.events.queue.put(
        ("state", {"serial": SERIAL, "state": {"online": False}})
    )
    await hass.async_block_till_done()
    assert hass.states.get(f"sensor.{PREFIX}_battery").state == STATE_UNAVAILABLE
    assert hass.states.get(f"notify.{PREFIX}_message").state != STATE_UNAVAILABLE


async def test_button_runs_action(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """A back-button press runs the chosen script and fires an event."""
    hass.states.async_set("script.lights", "off", {"friendly_name": "Lights"})
    calls = async_mock_service(hass, "script", "turn_on")
    events = async_capture_events(hass, EVENT_BUTTON)
    await setup(hass, config_entry)
    await mock_client.events.queue.put(
        ("button", {"serial": SERIAL, "action": "script.lights"})
    )
    await hass.async_block_till_done()
    assert len(calls) == 1
    assert calls[0].data[ATTR_ENTITY_ID] == "script.lights"
    assert events[0].data == {"serial": SERIAL, "action": "script.lights"}
    # anything other than a script, scene or switch is never run
    calls_lock = async_mock_service(hass, "lock", "unlock")
    hass.states.async_set("lock.door", "locked")
    await mock_client.events.queue.put(
        ("button", {"serial": SERIAL, "action": "lock.door"})
    )
    await hass.async_block_till_done()
    assert calls_lock == []


async def test_actions_pushed(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry, freezer
) -> None:
    """wire-pod gets the list of scripts, scenes and switches."""
    hass.states.async_set("script.lights", "off", {"friendly_name": "Lights"})
    hass.states.async_set("light.desk", "off", {"friendly_name": "Desk"})
    await setup(hass, config_entry)
    freezer.tick(3)
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    mock_client.set_actions.assert_awaited_with(
        [{"entity_id": "script.lights", "name": "Lights"}]
    )


async def test_robot_removed_from_wirepod(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """A robot wire-pod no longer knows is removed with its entities."""
    await setup(hass, config_entry)
    dev_reg = dr.async_get(hass)
    assert dev_reg.async_get_device_by_identifier(
        (DOMAIN, SERIAL), config_entry.entry_id
    )
    mock_client.robots.side_effect = None
    mock_client.robots.return_value = []
    await config_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert (
        dev_reg.async_get_device_by_identifier((DOMAIN, SERIAL), config_entry.entry_id)
        is None
    )


async def test_robot_version_updated(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """The robot's software version follows what wire-pod reports."""
    await setup(hass, config_entry)
    updated = robots()
    updated[0]["version"] = "WallyOS 1.3.5"
    mock_client.robots.side_effect = None
    mock_client.robots.return_value = updated
    await config_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, SERIAL), config_entry.entry_id
    )
    assert device.sw_version == "WallyOS 1.3.5"


async def test_only_robot_devices(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Only robots become devices; the old empty wire-pod device is removed."""
    config_entry.add_to_hass(hass)
    dev_reg = dr.async_get(hass)
    old_hub = dev_reg.async_get_or_create(
        config_entry_id=config_entry.entry_id,
        identifiers={(DOMAIN, SERVER_ID)},
        name="wire-pod",
    )
    robot_before = dev_reg.async_get_or_create(
        config_entry_id=config_entry.entry_id,
        identifiers={(DOMAIN, SERIAL)},
        name="Vector-A1B2",
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert dev_reg.async_get(old_hub.id) is None
    devices = dr.async_entries_for_config_entry(dev_reg, config_entry.entry_id)
    assert [d.id for d in devices] == [robot_before.id]
    assert devices[0].configuration_url == "http://192.168.1.112:8080/#robot/" + SERIAL
    assert hass.states.get(f"sensor.{PREFIX}_battery").state == "80"


async def test_head_temperature_added_when_reported(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """The head temperature sensor appears once the robot reports it."""
    await setup(hass, config_entry)
    assert hass.states.get(f"sensor.{PREFIX}_head_temperature") is None
    coordinator = config_entry.runtime_data
    pushed = dict(state()[SERIAL], head_temperature_c=38.5)
    coordinator._handle_event("state", {"serial": SERIAL, "state": pushed})
    await hass.async_block_till_done()
    head = hass.states.get(f"sensor.{PREFIX}_head_temperature")
    assert head.state == "38.5"
    assert head.attributes["friendly_name"] == "Vector-A1B2 Head temperature"


async def test_announce_keeps_unique_id(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Announce keeps the 1.1.0 unique id, so existing installs keep their entity."""
    await setup(hass, config_entry)
    entry = er.async_get(hass).async_get(f"notify.{PREFIX}_announce")
    assert entry.unique_id == f"{SERIAL}_announcement"
    assert hass.states.get(entry.entity_id).attributes["friendly_name"] == (
        "Vector-A1B2 Announce"
    )


async def test_device_name_fallback(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """A robot without a name in wire-pod is called Vector and its serial's end."""
    unnamed = robots()
    unnamed[0]["name"] = ""
    mock_client.robots.side_effect = None
    mock_client.robots.return_value = unnamed
    await setup(hass, config_entry)
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, SERIAL), config_entry.entry_id
    )
    assert device.name == "Vector 0145"
