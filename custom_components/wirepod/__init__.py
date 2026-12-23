"""The wire-pod integration: messages, announcements, sensors and settings for Vector robots."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID, CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import WirePodClient, WirePodError
from .const import ATTR_URGENT, CONF_KEY, DOMAIN, SERVICE_ANNOUNCE
from .coordinator import WirePodConfigEntry, WirePodCoordinator

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.NOTIFY,
    Platform.SELECT,
    Platform.SENSOR,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

ANNOUNCE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): vol.All(cv.ensure_list, [cv.string]),
        vol.Required("message"): vol.All(cv.string, vol.Length(min=1, max=500)),
        vol.Optional(ATTR_URGENT, default=False): cv.boolean,
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the wirepod.announce action."""

    async def announce(call: ServiceCall) -> None:
        dev_reg = dr.async_get(hass)
        for device_id in call.data[ATTR_DEVICE_ID]:
            device = dev_reg.async_get(device_id)
            serial, entry = None, None
            if device:
                serial = next(
                    (i[1] for i in device.identifiers if i[0] == DOMAIN), None
                )
                for entry_id in device.config_entries:
                    e = hass.config_entries.async_get_entry(entry_id)
                    if e and e.domain == DOMAIN:
                        entry = e
            if serial is None or entry is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="not_a_robot",
                    translation_placeholders={"device_id": device_id},
                )
            if entry.state is not ConfigEntryState.LOADED:
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="not_loaded"
                )
            try:
                await entry.runtime_data.client.announce(
                    serial, call.data["message"], call.data[ATTR_URGENT]
                )
            except WirePodError as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="send_failed",
                    translation_placeholders={"error": str(err)},
                ) from err

    hass.services.async_register(DOMAIN, SERVICE_ANNOUNCE, announce, ANNOUNCE_SCHEMA)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: WirePodConfigEntry) -> bool:
    """Connect to wire-pod."""
    client = WirePodClient(
        async_get_clientsession(hass),
        entry.data[CONF_HOST],
        entry.data[CONF_PORT],
        entry.data[CONF_KEY],
    )
    coordinator = WirePodCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.unique_id or entry.entry_id)},
        name=entry.title,
        manufacturer="wire-pod",
        model="wire-pod server",
        sw_version=coordinator.server_info.get("version") or None,
        configuration_url=f"http://{entry.data[CONF_HOST]}:{entry.data[CONF_PORT]}/",
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_create_background_task(
        hass, coordinator.async_listen(), f"{DOMAIN}_events_{entry.entry_id}"
    )
    coordinator.async_start_action_tracking()

    @callback
    def sync_robot_devices() -> None:
        """Remove robots that wire-pod no longer knows; keep software versions current."""
        dev_reg = dr.async_get(hass)
        hub = entry.unique_id or entry.entry_id
        robots = coordinator.data.robots
        for device in dr.async_entries_for_config_entry(dev_reg, entry.entry_id):
            serials = {i[1] for i in device.identifiers if i[0] == DOMAIN}
            if hub in serials:
                continue
            known = serials & set(robots)
            if not known:
                dev_reg.async_update_device(
                    device.id, remove_config_entry_id=entry.entry_id
                )
                continue
            version = robots[next(iter(known))].get("version") or None
            if version and device.sw_version != version:
                dev_reg.async_update_device(device.id, sw_version=version)

    sync_robot_devices()
    entry.async_on_unload(coordinator.async_add_listener(sync_robot_devices))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WirePodConfigEntry) -> bool:
    """Disconnect from wire-pod."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: WirePodConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Allow removing a robot that wire-pod no longer knows."""
    return not any(
        ident[0] == DOMAIN and ident[1] in entry.runtime_data.data.robots
        for ident in device.identifiers
    )
