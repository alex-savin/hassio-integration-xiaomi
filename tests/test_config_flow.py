"""Config, reauthentication and reconfiguration flows."""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.xiaomi import const

from .conftest import FakeAddon, settle


def user_input(url: str, **more: Any) -> dict[str, Any]:
    return {
        const.CONF_WS_URL: url,
        const.CONF_USERNAME: "user",
        const.CONF_PASSWORD: "pw",
        const.CONF_REGION: "de",
        const.CONF_DEVICE_ID: "device",
        **more,
    }


async def submit(hass: HomeAssistant, data: dict[str, Any]) -> Any:
    form = await hass.config_entries.flow.async_init(
        const.DOMAIN, context={"source": SOURCE_USER}
    )
    return await hass.config_entries.flow.async_configure(form["flow_id"], data)


async def finish(hass: HomeAssistant) -> None:
    await settle(hass)
    for entry in hass.config_entries.async_entries(const.DOMAIN):
        await hass.config_entries.async_unload(entry.entry_id)


async def test_user(hass: HomeAssistant, addon: FakeAddon) -> None:
    result = await submit(hass, user_input(addon.url.removesuffix("/ws")))
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == user_input(addon.url)
    await finish(hass)


async def test_user_with_code(hass: HomeAssistant, addon: FakeAddon) -> None:
    addon.login_needs_code = True
    addon.token = "secret"
    data = user_input(addon.url, api_token="secret")
    result = await submit(hass, data)
    assert result["step_id"] == "verify"
    assert addon.paths() == ["/auth/config", "/auth/send_code"]

    configure = hass.config_entries.flow.async_configure
    result = await configure(result["flow_id"], {"code": "0"})
    assert result["errors"] == {"base": "invalid_code"}
    result = await configure(result["flow_id"], {"code": "12 34&5"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == data
    await finish(hass)


@pytest.mark.parametrize(
    ("status", "error"),
    [(422, "invalid_auth"), (502, "cannot_connect"), (400, "cannot_connect")],
)
async def test_user_login_errors(
    hass: HomeAssistant, addon: FakeAddon, status: int, error: str
) -> None:
    addon.login_status = status
    result = await submit(hass, user_input(addon.url))
    assert result["errors"] == {"base": error}


async def test_user_connection_errors(hass: HomeAssistant, addon: FakeAddon) -> None:
    result = await submit(hass, user_input("host"))
    assert result["errors"] == {const.CONF_WS_URL: "invalid_url"}
    result = await submit(hass, user_input("ws://127.0.0.1:1/ws"))
    assert result["errors"] == {"base": "cannot_connect"}
    addon.token = "secret"
    result = await submit(hass, user_input(addon.url))
    assert result["errors"] == {"base": "invalid_api_token"}


async def test_reauth(
    hass: HomeAssistant, addon: FakeAddon, entry: MockConfigEntry
) -> None:
    addon.login_needs_code = True
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    configure = hass.config_entries.flow.async_configure
    result = await configure(result["flow_id"], {const.CONF_PASSWORD: "new"})
    assert result["step_id"] == "verify"
    result = await configure(result["flow_id"], {"code": "12 34&5"})
    assert result["reason"] == "reauth_successful"
    assert entry.data[const.CONF_PASSWORD] == "new"
    assert entry.data[const.CONF_DEVICE_ID] == "device"
    await finish(hass)


async def test_reconfigure(
    hass: HomeAssistant, addon: FakeAddon, entry: MockConfigEntry
) -> None:
    addon.token = "secret"
    result = await entry.start_reconfigure_flow(hass)
    configure = hass.config_entries.flow.async_configure
    result = await configure(result["flow_id"], {const.CONF_WS_URL: addon.url})
    assert result["errors"] == {"base": "invalid_api_token"}
    result = await configure(
        result["flow_id"], {const.CONF_WS_URL: addon.url, "api_token": "secret"}
    )
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["api_token"] == "secret"
    assert entry.data[const.CONF_PASSWORD] == "old"
    await finish(hass)
