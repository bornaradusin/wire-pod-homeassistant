"""Fixtures for the wire-pod tests."""

from __future__ import annotations

import asyncio
from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from homeassistant.const import CONF_HOST, CONF_PORT

from custom_components.wallyos.const import CONF_KEY, DOMAIN
from pytest_homeassistant_custom_component.common import MockConfigEntry

SERIAL = "00e20145"
SERVER_ID = "3f1c2a90-1111-4222-8333-944455556666"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load custom integrations in every test."""


def robots() -> list[dict[str, Any]]:
    return [
        {
            "serial": SERIAL,
            "name": "Vector-A1B2",
            "ip": "192.168.1.50",
            "online": True,
            "wallyos": True,
            "version": "WallyOS 1.3.4",
            "os_version": "3.0.2.120d",
        }
    ]


def state() -> dict[str, dict[str, Any]]:
    return {
        SERIAL: {
            "online": True,
            "battery_percent": 80,
            "battery_volts": 4.0,
            "charging": True,
            "on_charger": True,
            "asleep": False,
            "touched": False,
            "picked_up": False,
            "temperature_c": 41.0,
            "cpu_temperature_c": 55.5,
        }
    }


def settings() -> dict[str, Any]:
    return {
        "back_button": {
            "value": "listen",
            "action": "",
            "options": [
                {"id": "listen"},
                {"id": "home_assistant"},
                {"id": "mute"},
                {"id": "time_weather"},
            ],
        },
        "light_pack": {
            "value": "anki",
            "options": [
                {"id": "anki", "name": "Anki"},
                {"id": "wireos", "name": "WireOS"},
            ],
        },
    }


class FakeEvents:
    """An event stream the tests can push into."""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue()

    def __call__(self):
        return self._gen()

    async def _gen(self):
        while True:
            yield await self.queue.get()


@pytest.fixture
def mock_client() -> Generator[MagicMock]:
    """A wire-pod client that answers like a real one."""
    client = MagicMock()
    client.info = AsyncMock(
        return_value={"id": SERVER_ID, "name": "wire-pod", "version": "1.1.3", "api": 1}
    )
    client.robots = AsyncMock(side_effect=lambda: robots())
    client.state = AsyncMock(side_effect=lambda: state())
    client.settings = AsyncMock(side_effect=lambda serial: settings())
    client.set_settings = AsyncMock(return_value=settings())
    client.message = AsyncMock(return_value={"ok": True})
    client.announce = AsyncMock(return_value={"ok": True})
    client.set_actions = AsyncMock(return_value=None)
    client.events = FakeEvents()
    with (
        patch("custom_components.wallyos.WirePodClient", return_value=client),
        patch(
            "custom_components.wallyos.config_flow.WirePodClient", return_value=client
        ),
    ):
        yield client


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A set-up wire-pod."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="WallyOS (192.168.1.112)",
        unique_id=SERVER_ID,
        data={CONF_HOST: "192.168.1.112", CONF_PORT: 8080, CONF_KEY: "wp_secret"},
    )
