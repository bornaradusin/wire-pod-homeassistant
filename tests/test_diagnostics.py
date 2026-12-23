"""Diagnostics never contain the key or addresses."""

from __future__ import annotations

from unittest.mock import MagicMock

from homeassistant.core import HomeAssistant

from custom_components.wallyos.diagnostics import async_get_config_entry_diagnostics
from pytest_homeassistant_custom_component.common import MockConfigEntry


async def test_diagnostics_redacted(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """The key, host, ids and IPs are redacted."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    text = str(diag)
    assert "wp_secret" not in text
    assert "192.168.1.112" not in text
    assert "192.168.1.50" not in text
    assert diag["data"]["state"]["00e20145"]["battery_percent"] == 80
    assert diag["data"]["robots"]["00e20145"]["os_version"] == "3.0.2.120d"
