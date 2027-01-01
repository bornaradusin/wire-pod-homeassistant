"""Small async client for wire-pod's Home Assistant API (/api-ha/)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
import json
from typing import Any

import aiohttp


class WirePodError(Exception):
    """wire-pod could not be reached or answered with an error."""


class WirePodAuthError(WirePodError):
    """The access key is missing or wrong."""


class WirePodClient:
    """Talks to one wire-pod server."""

    def __init__(
        self, session: aiohttp.ClientSession, host: str, port: int, key: str
    ) -> None:
        """Set up the client."""
        self._session = session
        self._base = f"http://{host}:{port}/api-ha"
        self._headers = {"Authorization": f"Bearer {key}"}

    async def _request(
        self,
        method: str,
        path: str,
        data: dict[str, Any] | None = None,
        *,
        raw: bool = False,
    ) -> Any:
        try:
            async with self._session.request(
                method,
                f"{self._base}/{path}",
                json=data,
                headers=self._headers,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                if resp.status in (401, 403):
                    raise WirePodAuthError(await _error_text(resp))
                if resp.status >= 400:
                    raise WirePodError(await _error_text(resp))
                if raw:
                    return await resp.read()
                return await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, json.JSONDecodeError) as err:
            raise WirePodError(str(err) or type(err).__name__) from err

    async def info(self) -> dict[str, Any]:
        """Return wire-pod's id, name and version."""
        return await self._request("GET", "info")

    async def robots(self) -> list[dict[str, Any]]:
        """Return the robots wire-pod knows."""
        return (await self._request("GET", "robots")).get("robots", [])

    async def state(self) -> dict[str, dict[str, Any]]:
        """Return the sensor state of every robot, keyed by serial."""
        return (await self._request("GET", "state")).get("robots", {})

    async def settings(self, serial: str) -> dict[str, Any]:
        """Return a robot's WallyOS settings as wire-pod holds them."""
        return await self._request("GET", f"settings?serial={serial}")

    async def set_settings(self, serial: str, **values: Any) -> dict[str, Any]:
        """Change some of a robot's WallyOS settings; returns all of them."""
        return await self._request("POST", "settings", {"serial": serial, **values})

    async def update(self, serial: str, action: str = "update") -> dict[str, Any]:
        """Start the WallyOS update on a robot ("update"), or look for a release ("check")."""
        return await self._request(
            "POST", "update", {"serial": serial, "action": action}
        )

    async def power(self, serial: str, action: str) -> dict[str, Any]:
        """Restart ("restart") or power off ("power_off") a robot."""
        return await self._request(
            "POST", "power", {"serial": serial, "action": action}
        )

    async def command(self, serial: str, command: str) -> dict[str, Any]:
        """Send one of the commands wire-pod lists in the robot's settings."""
        return await self._request(
            "POST", "command", {"serial": serial, "command": command}
        )

    async def camera(self, serial: str) -> bytes:
        """Return one picture (JPEG) from a robot's camera."""
        return await self._request("GET", f"camera?serial={serial}", raw=True)

    async def stats(self, serial: str) -> dict[str, Any]:
        """Return a robot's lifetime statistics."""
        return await self._request("GET", f"stats?serial={serial}")

    async def message(self, serial: str, text: str) -> dict[str, Any]:
        """Send a message to a robot."""
        return await self._request("POST", "message", {"serial": serial, "text": text})

    async def announce(self, serial: str, text: str, urgent: bool) -> dict[str, Any]:
        """Send an announcement to a robot."""
        return await self._request(
            "POST", "announce", {"serial": serial, "text": text, "urgent": urgent}
        )

    async def set_actions(self, actions: list[dict[str, str]]) -> None:
        """Tell wire-pod which scripts, scenes and switches the back button may run."""
        await self._request("POST", "actions", {"actions": actions})

    async def events(self) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        """Yield (event, data) from wire-pod's live event stream until it closes."""
        try:
            async with self._session.get(
                f"{self._base}/events",
                headers=self._headers,
                timeout=aiohttp.ClientTimeout(
                    total=None, sock_connect=15, sock_read=90
                ),
            ) as resp:
                if resp.status in (401, 403):
                    raise WirePodAuthError(await _error_text(resp))
                if resp.status >= 400:
                    raise WirePodError(await _error_text(resp))
                event, data = "message", ""
                async for raw in resp.content:
                    line = raw.decode("utf-8", "replace").rstrip("\r\n")
                    if not line:
                        if data:
                            try:
                                yield event, json.loads(data)
                            except json.JSONDecodeError:
                                pass
                        event, data = "message", ""
                    elif line.startswith("event:"):
                        event = line[6:].strip()
                    elif line.startswith("data:"):
                        data += line[5:].strip()
        except (aiohttp.ClientError, TimeoutError, asyncio.IncompleteReadError) as err:
            raise WirePodError(str(err) or type(err).__name__) from err


async def _error_text(resp: aiohttp.ClientResponse) -> str:
    try:
        body = await resp.json(content_type=None)
        return str(body.get("error") or body)
    except (aiohttp.ClientError, ValueError, AttributeError):
        return f"HTTP {resp.status}"
