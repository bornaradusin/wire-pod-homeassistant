"""Diagnostics for wire-pod (the access key is removed)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .const import CONF_KEY
from .coordinator import WirePodConfigEntry

TO_REDACT = {CONF_KEY, CONF_HOST, "ip", "id", "unique_id", "title"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: WirePodConfigEntry
) -> dict[str, Any]:
    """Return what the integration knows, without secrets or addresses."""
    coordinator = entry.runtime_data
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "server": async_redact_data(coordinator.server_info, TO_REDACT),
        "data": async_redact_data(asdict(coordinator.data), TO_REDACT),
    }
