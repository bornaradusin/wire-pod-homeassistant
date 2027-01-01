"""Data for the wire-pod integration: polled now and then, pushed live by wire-pod."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, EVENT_STATE_CHANGED
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import WirePodAuthError, WirePodClient, WirePodError
from .const import ACTION_DOMAINS, DOMAIN, EVENT_BUTTON

_LOGGER = logging.getLogger(__name__)

# the event stream keeps things live; this poll is only a safety net
POLL_INTERVAL = timedelta(minutes=5)
RECONNECT_DELAY = 10


@dataclass
class WirePodData:
    """What wire-pod knows about its robots."""

    robots: dict[str, dict[str, Any]] = field(default_factory=dict)
    state: dict[str, dict[str, Any]] = field(default_factory=dict)
    settings: dict[str, dict[str, Any]] = field(default_factory=dict)
    stats: dict[str, dict[str, Any]] = field(default_factory=dict)


type WirePodConfigEntry = ConfigEntry[WirePodCoordinator]


class WirePodCoordinator(DataUpdateCoordinator[WirePodData]):
    """Keeps robots, sensors and settings up to date."""

    config_entry: WirePodConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: WirePodConfigEntry, client: WirePodClient
    ) -> None:
        """Set up the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=POLL_INTERVAL,
        )
        self.client = client
        self.server_info: dict[str, Any] = {}
        self._actions_sent: list[dict[str, str]] | None = None
        self._actions_task: asyncio.TimerHandle | None = None

    def robot_page(self, serial: str) -> str:
        """The robot's page on wire-pod."""
        data = self.config_entry.data
        return f"http://{data[CONF_HOST]}:{data[CONF_PORT]}/#robot/{serial}"

    async def _async_setup(self) -> None:
        try:
            self.server_info = await self.client.info()
        except WirePodAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except WirePodError as err:
            raise UpdateFailed(f"wire-pod isn't reachable: {err}") from err

    async def _async_update_data(self) -> WirePodData:
        try:
            robots = await self.client.robots()
            state = await self.client.state()
            settings: dict[str, dict[str, Any]] = {}
            for robot in robots:
                try:
                    settings[robot["serial"]] = await self.client.settings(
                        robot["serial"]
                    )
                except WirePodAuthError:
                    raise
                except WirePodError:
                    if self.data and robot["serial"] in self.data.settings:
                        settings[robot["serial"]] = self.data.settings[robot["serial"]]
            stats = await self._async_stats(settings)
        except WirePodAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except WirePodError as err:
            raise UpdateFailed(f"wire-pod isn't reachable: {err}") from err
        return WirePodData(
            robots={r["serial"]: r for r in robots},
            state=state,
            settings=settings,
            stats=stats,
        )

    async def _async_stats(
        self, settings: dict[str, dict[str, Any]]
    ) -> dict[str, dict[str, Any]]:
        """Lifetime statistics, from wire-pods that have them (they list commands too)."""
        stats: dict[str, dict[str, Any]] = {}
        for serial, values in settings.items():
            if not values.get("commands"):
                continue
            try:
                fresh = await self.client.stats(serial)
                # wire-pod keeps stats in memory only: after it restarts with the robot off, the
                # fields come back empty, so the last known values stay
                old = self.data.stats.get(serial, {}) if self.data else {}
                stats[serial] = {
                    key: old.get(key) if value is None else value
                    for key, value in {**old, **fresh}.items()
                }
            except WirePodAuthError:
                raise
            except WirePodError:
                if self.data and serial in self.data.stats:
                    stats[serial] = self.data.stats[serial]
        return stats

    # ---- live events ----

    async def async_listen(self) -> None:
        """Follow wire-pod's event stream; reconnect when it drops."""
        while True:
            try:
                async for event, data in self.client.events():
                    self._handle_event(event, data)
            except WirePodAuthError:
                self.config_entry.async_start_reauth(self.hass)
                return
            except WirePodError as err:
                _LOGGER.debug("wire-pod event stream closed: %s", err)
            await asyncio.sleep(RECONNECT_DELAY)
            # catch up on anything missed while disconnected
            await self.async_request_refresh()

    @callback
    def _handle_event(self, event: str, data: dict[str, Any]) -> None:
        if self.data is None:
            return
        serial = data.get("serial", "")
        if event == "hello":
            # wire-pod (re)connected: it wants the action list again
            self._actions_sent = None
            self.async_push_actions()
        elif event == "state" and serial:
            self.data.state[serial] = data.get("state", {})
            self.async_set_updated_data(self.data)
        elif event == "settings" and serial:
            self.data.settings[serial] = data.get("settings", {})
            self.async_set_updated_data(self.data)
        elif event == "robots":
            self.hass.async_create_task(self.async_request_refresh())
        elif event == "button" and serial:
            self.hass.async_create_task(self._run_button_action(serial, data))

    async def _run_button_action(self, serial: str, data: dict[str, Any]) -> None:
        entity_id = str(data.get("action", ""))
        self.hass.bus.async_fire(EVENT_BUTTON, {"serial": serial, "action": entity_id})
        domain = entity_id.split(".", 1)[0]
        if domain not in ACTION_DOMAINS or self.hass.states.get(entity_id) is None:
            _LOGGER.warning(
                "Back button action %s isn't a script, scene or switch", entity_id
            )
            return
        service = "toggle" if domain == "switch" else "turn_on"
        await self.hass.services.async_call(
            domain, service, {"entity_id": entity_id}, blocking=False
        )

    # ---- the action list for the back-button picker ----

    def _actions(self) -> list[dict[str, str]]:
        # the robots' own switches (habitat, bedtime, ...) are settings, not actions
        ent_reg = er.async_get(self.hass)
        out = [
            {"entity_id": s.entity_id, "name": s.name}
            for domain in ACTION_DOMAINS
            for s in self.hass.states.async_all(domain)
            if not (
                (entry := ent_reg.async_get(s.entity_id)) and entry.platform == DOMAIN
            )
        ]
        return sorted(
            out, key=lambda a: (a["entity_id"].split(".")[0], a["name"].lower())
        )

    @callback
    def async_push_actions(self, _event: Event | None = None) -> None:
        """Send the action list to wire-pod soon (batched)."""
        if _event is not None:
            entity_id = _event.data.get("entity_id", "")
            if entity_id.split(".", 1)[0] not in ACTION_DOMAINS:
                return
            old, new = _event.data.get("old_state"), _event.data.get("new_state")
            # only additions, removals and renames matter
            if old and new and old.name == new.name:
                return
        if self._actions_task:
            self._actions_task.cancel()
        self._actions_task = self.hass.loop.call_later(
            2, lambda: self.hass.async_create_task(self._send_actions())
        )

    async def _send_actions(self) -> None:
        actions = self._actions()
        if actions == self._actions_sent:
            return
        try:
            await self.client.set_actions(actions)
            self._actions_sent = actions
        except WirePodError as err:
            _LOGGER.debug("Couldn't send the action list to wire-pod: %s", err)

    @callback
    def async_start_action_tracking(self) -> None:
        """Keep wire-pod's action list in step with Home Assistant."""
        self.config_entry.async_on_unload(
            self.hass.bus.async_listen(EVENT_STATE_CHANGED, self.async_push_actions)
        )
        self.config_entry.async_on_unload(self._cancel_actions_timer)
        self.async_push_actions()

    @callback
    def _cancel_actions_timer(self) -> None:
        if self._actions_task:
            self._actions_task.cancel()
