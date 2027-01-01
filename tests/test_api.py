"""The HTTP client against a mocked wire-pod."""

from __future__ import annotations

import aiohttp
import pytest

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.wallyos.api import WirePodAuthError, WirePodClient, WirePodError
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

URL = "http://wirepod.local:8080/api-ha"


def client(hass: HomeAssistant) -> WirePodClient:
    return WirePodClient(async_get_clientsession(hass), "wirepod.local", 8080, "wp_key")


async def test_calls(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Every call reaches the right endpoint with the key."""
    aioclient_mock.get(f"{URL}/info", json={"id": "abc", "name": "wire-pod"})
    aioclient_mock.get(f"{URL}/robots", json={"robots": [{"serial": "00e20145"}]})
    aioclient_mock.get(f"{URL}/state", json={"robots": {"00e20145": {"online": True}}})
    aioclient_mock.get(f"{URL}/settings?serial=00e20145", json={"light_pack": {}})
    aioclient_mock.get(f"{URL}/stats?serial=00e20145", json={"time_on_s": 60})
    aioclient_mock.get(f"{URL}/camera?serial=00e20145", content=b"\xff\xd8")
    for p in ("settings", "message", "announce", "actions", "command"):
        aioclient_mock.post(f"{URL}/{p}", json={"ok": True})
    c = client(hass)
    assert (await c.info())["id"] == "abc"
    assert await c.robots() == [{"serial": "00e20145"}]
    assert (await c.state())["00e20145"]["online"] is True
    assert "light_pack" in await c.settings("00e20145")
    await c.set_settings("00e20145", light_pack="anki")
    await c.message("00e20145", "Hi")
    await c.announce("00e20145", "Door", True)
    assert (await c.stats("00e20145"))["time_on_s"] == 60
    assert await c.camera("00e20145") == b"\xff\xd8"
    await c.command("00e20145", "dance")
    await c.set_actions([{"entity_id": "script.a", "name": "A"}])
    calls = {str(call[1]): call for call in aioclient_mock.mock_calls}
    assert calls[f"{URL}/announce"][2] == {
        "serial": "00e20145",
        "text": "Door",
        "urgent": True,
    }
    assert calls[f"{URL}/command"][2] == {"serial": "00e20145", "command": "dance"}
    assert calls[f"{URL}/settings"][2] == {"serial": "00e20145", "light_pack": "anki"}
    assert all(
        call[3]["Authorization"] == "Bearer wp_key"
        for call in aioclient_mock.mock_calls
    )


async def test_errors(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A wrong key, an error answer and an unreachable server raise the right errors."""
    aioclient_mock.get(f"{URL}/info", status=401, json={"error": "access key needed"})
    aioclient_mock.post(
        f"{URL}/message", status=502, json={"error": "the robot is busy"}
    )
    aioclient_mock.get(f"{URL}/robots", exc=aiohttp.ClientConnectionError())
    aioclient_mock.get(f"{URL}/events", status=401, text="no")
    c = client(hass)
    with pytest.raises(WirePodAuthError, match="access key"):
        await c.info()
    with pytest.raises(WirePodError, match="busy"):
        await c.message("00e20145", "x")
    with pytest.raises(WirePodError):
        await c.robots()
    with pytest.raises(WirePodAuthError):
        _ = [e async for e in c.events()]


async def test_events(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """The event stream is parsed into (event, data) pairs; bad data is skipped."""
    aioclient_mock.get(
        f"{URL}/events",
        text=(
            'event: hello\ndata: {"id":"abc"}\n\n: ping\n\n'
            'event: state\ndata: {"serial":"00e20145",\ndata: "state":{"online":true}}\n\n'
            "event: bad\ndata: {not json\n\n"
        ),
    )
    events = [e async for e in client(hass).events()]
    assert events == [
        ("hello", {"id": "abc"}),
        ("state", {"serial": "00e20145", "state": {"online": True}}),
    ]
