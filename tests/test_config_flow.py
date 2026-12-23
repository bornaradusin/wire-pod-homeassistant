"""Config flow tests."""

from __future__ import annotations

from collections.abc import Generator
from ipaddress import ip_address
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from homeassistant.config_entries import SOURCE_USER, SOURCE_ZEROCONF
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from custom_components.wallyos.api import WirePodAuthError, WirePodError
from custom_components.wallyos.const import CONF_KEY, DOMAIN
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import SERVER_ID


@pytest.fixture(autouse=True)
def mock_setup_entry() -> Generator[AsyncMock]:
    """Flows here don't set up the integration itself."""
    with patch(
        "custom_components.wallyos.async_setup_entry", return_value=True
    ) as mock:
        yield mock


ZEROCONF = ZeroconfServiceInfo(
    ip_address=ip_address("192.168.1.112"),
    ip_addresses=[ip_address("192.168.1.112")],
    hostname="wire-pod-3f1c2a.local.",
    name="wire-pod 3f1c2a._wirepod._tcp.local.",
    port=8080,
    type="_wirepod._tcp.local.",
    properties={"id": SERVER_ID, "version": "1.1.3", "api": "1"},
)


async def test_user_flow(hass: HomeAssistant, mock_client: MagicMock) -> None:
    """Typing the address and the key sets it up."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.112", CONF_PORT: 8080}
    )
    assert result["step_id"] == "key"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_KEY: " wp_secret "}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "WallyOS (192.168.1.112)"
    assert result["data"] == {
        CONF_HOST: "192.168.1.112",
        CONF_PORT: 8080,
        CONF_KEY: "wp_secret",
    }
    assert result["result"].unique_id == SERVER_ID


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (WirePodAuthError("no"), "invalid_auth"),
        (WirePodError("down"), "cannot_connect"),
    ],
)
async def test_key_errors_recover(
    hass: HomeAssistant, mock_client: MagicMock, error: Exception, reason: str
) -> None:
    """A wrong key or an unreachable server shows an error, and a retry works."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.112", CONF_PORT: 8080}
    )
    mock_client.info.side_effect = error
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_KEY: "bad"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": reason}
    mock_client.info.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_KEY: "wp_secret"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_already_configured(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """The same wire-pod twice is refused."""
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "wirepod.local", CONF_PORT: 8080}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_KEY: "wp_secret"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_zeroconf_flow(hass: HomeAssistant, mock_client: MagicMock) -> None:
    """A wire-pod found on the network asks only for the key."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=ZEROCONF
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "key"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_KEY: "wp_secret"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_HOST] == "192.168.1.112"


async def test_zeroconf_updates_address(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """A known wire-pod at a new address gets the new address."""
    config_entry.add_to_hass(hass)
    info = ZeroconfServiceInfo(
        ip_address=ip_address("192.168.1.99"),
        ip_addresses=[ip_address("192.168.1.99")],
        hostname=ZEROCONF.hostname,
        name=ZEROCONF.name,
        port=8080,
        type=ZEROCONF.type,
        properties=ZEROCONF.properties,
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=info
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert config_entry.data[CONF_HOST] == "192.168.1.99"


async def test_zeroconf_without_id(hass: HomeAssistant, mock_client: MagicMock) -> None:
    """Something without an id isn't wire-pod."""
    info = ZeroconfServiceInfo(
        ip_address=ip_address("192.168.1.5"),
        ip_addresses=[ip_address("192.168.1.5")],
        hostname="x.local.",
        name="x._wirepod._tcp.local.",
        port=8080,
        type="_wirepod._tcp.local.",
        properties={},
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=info
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_wirepod"


async def test_reauth(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """A new key replaces the old one."""
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    mock_client.info.side_effect = WirePodAuthError("no")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_KEY: "bad"}
    )
    assert result["errors"] == {"base": "invalid_auth"}
    mock_client.info.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_KEY: "wp_new"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_KEY] == "wp_new"


async def test_reconfigure(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """The address can be changed."""
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.120", CONF_PORT: 8081}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data[CONF_HOST] == "192.168.1.120"
    assert config_entry.data[CONF_PORT] == 8081


async def test_reconfigure_other_server(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """An address that belongs to another wire-pod is refused."""
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reconfigure_flow(hass)
    mock_client.info.return_value = {"id": "another", "name": "wire-pod"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.120", CONF_PORT: 8080}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_server"
