"""Config flow for wire-pod: found on the network or typed in, then the access key."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .api import WirePodAuthError, WirePodClient, WirePodError
from .const import CONF_KEY, DEFAULT_PORT, DOMAIN

# the access key is a secret: hidden while typed
KEY_SCHEMA = vol.Schema(
    {vol.Required(CONF_KEY): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}
)


class WirePodConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a wire-pod server."""

    VERSION = 1

    def __init__(self) -> None:
        """Start a flow."""
        self._host: str | None = None
        self._port: int = DEFAULT_PORT

    async def _check(self, host: str, port: int, key: str) -> dict[str, Any]:
        client = WirePodClient(async_get_clientsession(self.hass), host, port, key)
        return await client.info()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Type in the address."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._host = user_input[CONF_HOST].strip()
            self._port = user_input[CONF_PORT]
            self._async_abort_entries_match(
                {CONF_HOST: self._host, CONF_PORT: self._port}
            )
            return await self.async_step_key()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST): str,
                    vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=65535)
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """wire-pod was found on the network."""
        server_id = discovery_info.properties.get("id")
        if not server_id:
            return self.async_abort(reason="not_wirepod")
        self._host = str(discovery_info.ip_address)
        self._port = discovery_info.port or DEFAULT_PORT
        await self.async_set_unique_id(server_id)
        self._abort_if_unique_id_configured(
            updates={CONF_HOST: self._host, CONF_PORT: self._port}
        )
        self.context["title_placeholders"] = {"host": self._host}
        return await self.async_step_key()

    async def async_step_key(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the access key."""
        errors: dict[str, str] = {}
        assert self._host is not None
        if user_input is not None:
            key = user_input[CONF_KEY].strip()
            try:
                info = await self._check(self._host, self._port, key)
            except WirePodAuthError:
                errors["base"] = "invalid_auth"
            except WirePodError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(info["id"], raise_on_progress=False)
                self._abort_if_unique_id_configured(
                    updates={
                        CONF_HOST: self._host,
                        CONF_PORT: self._port,
                        CONF_KEY: key,
                    }
                )
                return self.async_create_entry(
                    title=f"WallyOS ({self._host})",
                    data={CONF_HOST: self._host, CONF_PORT: self._port, CONF_KEY: key},
                )
        return self.async_show_form(
            step_id="key",
            data_schema=KEY_SCHEMA,
            errors=errors,
            description_placeholders={"url": f"http://{self._host}:{self._port}/#ha"},
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """The key stopped working."""
        self._host = entry_data[CONF_HOST]
        self._port = entry_data[CONF_PORT]
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new key."""
        errors: dict[str, str] = {}
        assert self._host is not None
        if user_input is not None:
            key = user_input[CONF_KEY].strip()
            try:
                info = await self._check(self._host, self._port, key)
            except WirePodAuthError:
                errors["base"] = "invalid_auth"
            except WirePodError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(info["id"])
                self._abort_if_unique_id_mismatch(reason="wrong_server")
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(), data_updates={CONF_KEY: key}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=KEY_SCHEMA,
            errors=errors,
            description_placeholders={"url": f"http://{self._host}:{self._port}/#ha"},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address."""
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = user_input[CONF_PORT]
            try:
                info = await self._check(host, port, entry.data[CONF_KEY])
            except WirePodAuthError:
                errors["base"] = "invalid_auth"
            except WirePodError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(info["id"])
                self._abort_if_unique_id_mismatch(reason="wrong_server")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_HOST: host, CONF_PORT: port}
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST, default=entry.data[CONF_HOST]): str,
                    vol.Required(CONF_PORT, default=entry.data[CONF_PORT]): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=65535)
                    ),
                }
            ),
            errors=errors,
        )
