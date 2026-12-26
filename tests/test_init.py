"""Setup, availability, states and services."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.xiaomi import const
from custom_components.xiaomi.helpers import http_base, normalize_ws_url

from .conftest import DID, VACUUM, FakeAddon, settle


def reauth_flows(hass: HomeAssistant) -> list:
    flows = hass.config_entries.flow.async_progress()
    return [f for f in flows if f["context"]["source"] == SOURCE_REAUTH]


@pytest.mark.parametrize(
    ("url", "ws", "http"),
    [
        ("ws://host:8080/ws", "ws://host:8080/ws", "http://host:8080"),
        ("ws://host:8080", "ws://host:8080/ws", "http://host:8080"),
        (" http://host:8080/ ", "ws://host:8080/ws", "http://host:8080"),
        ("wss://host/xiaomi/ws", "wss://host/xiaomi/ws", "https://host/xiaomi"),
    ],
)
def test_urls(url: str, ws: str, http: str) -> None:
    assert normalize_ws_url(url) == ws
    assert http_base(url) == http


@pytest.mark.parametrize("url", ["host:8080", "ftp://host/ws", "", "ws://"])
def test_bad_urls(url: str) -> None:
    with pytest.raises(ValueError):
        normalize_ws_url(url)


async def test_setup_and_unload(
    hass: HomeAssistant, addon: FakeAddon, loaded: MockConfigEntry
) -> None:
    assert hass.states.get("vacuum.robot").state == "docked"
    assert hass.states.get("sensor.robot_battery").state == "100"
    assert addon.paths() == []  # the add-on was logged in already

    assert await hass.config_entries.async_unload(loaded.entry_id)
    await settle(hass)
    assert const.DOMAIN not in hass.data
    assert not hass.services.has_service(const.DOMAIN, "clean_rooms")
    assert addon.sockets[-1].closed


async def test_setup_sends_credentials(
    hass: HomeAssistant, addon: FakeAddon, entry: MockConfigEntry
) -> None:
    addon.authenticated = False
    assert await hass.config_entries.async_setup(entry.entry_id)
    await settle(hass)
    assert addon.posts[0][1] == {
        "username": "user",
        "password": "old",
        "region": "de",
        "device_id": "device",
    }
    await hass.config_entries.async_unload(entry.entry_id)


async def test_setup_with_api_token(
    hass: HomeAssistant, addon: FakeAddon, entry: MockConfigEntry
) -> None:
    addon.token = "secret"
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert "API token" in entry.reason

    hass.config_entries.async_update_entry(
        entry, data={**entry.data, const.CONF_API_TOKEN: "secret"}
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await settle(hass)
    assert hass.states.get("vacuum.robot").state == "docked"
    await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("case", ["rejected", "needs_code", "code_pending"])
async def test_setup_asks_for_login(
    hass: HomeAssistant, addon: FakeAddon, entry: MockConfigEntry, case: str
) -> None:
    addon.authenticated = False
    addon.login_status = 422 if case == "rejected" else 200
    addon.login_needs_code = case == "needs_code"
    addon.requires_2fa = case == "code_pending"
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert len(reauth_flows(hass)) == 1
    if case == "code_pending":
        assert addon.paths() == []  # another login would send another code


async def test_setup_retries_an_outage(
    hass: HomeAssistant, addon: FakeAddon, entry: MockConfigEntry
) -> None:
    addon.authenticated = False
    addon.login_status = 502
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert reauth_flows(hass) == []


async def test_lost_login_asks_for_login(
    hass: HomeAssistant, addon: FakeAddon, loaded: MockConfigEntry
) -> None:
    addon.authenticated = False
    addon.login_status = 422
    await addon.send(hass, {"type": "auth_status", "authenticated": False})
    assert loaded.state is ConfigEntryState.SETUP_ERROR
    assert len(reauth_flows(hass)) == 1
    assert addon.paths() == ["/auth/config"]


async def test_unavailable_without_addon(
    hass: HomeAssistant, addon: FakeAddon, loaded: MockConfigEntry
) -> None:
    with patch("custom_components.xiaomi.RECONNECT_DELAY", 0.3):
        await addon.sockets[-1].close()
        await settle(hass)
        assert hass.states.get("vacuum.robot").state == "unavailable"
        assert hass.states.get("binary_sensor.robot_online").state == "unavailable"


async def test_reconnects(
    hass: HomeAssistant, addon: FakeAddon, loaded: MockConfigEntry
) -> None:
    with patch("custom_components.xiaomi.RECONNECT_DELAY", 0.01):
        await addon.sockets[-1].close()
        await settle(hass)
    assert len(addon.sockets) == 2
    assert hass.states.get("vacuum.robot").state == "docked"


async def test_failed_status_polls(
    hass: HomeAssistant, addon: FakeAddon, loaded: MockConfigEntry
) -> None:
    failed = {"did": DID, "name": "Robot", "online": False, "error": "timeout"}
    for _ in range(const.MAX_STATUS_FAILURES - 1):
        await addon.send(hass, {"devices": [failed]})
        assert hass.states.get("vacuum.robot").state == "docked"
        assert hass.states.get("sensor.robot_battery").state == "100"
    await addon.send(hass, {"devices": [failed]})
    assert hass.states.get("vacuum.robot").state == "unavailable"
    assert hass.states.get("binary_sensor.robot_online").state == "off"

    await addon.send(hass, {"devices": [VACUUM]})
    assert hass.states.get("vacuum.robot").state == "docked"


async def test_rooms_survive_cleaning(
    hass: HomeAssistant, addon: FakeAddon, loaded: MockConfigEntry
) -> None:
    cleaning = {k: v for k, v in VACUUM.items() if k != "rooms"}
    await addon.send(hass, {"devices": [{**cleaning, "state": "cleaning"}]})
    assert hass.states.get("vacuum.robot").state == "cleaning"
    room = hass.states.get("select.robot_target_room")
    assert room.attributes["options"] == ["Kitchen"]


async def test_fan_speeds(
    hass: HomeAssistant, addon: FakeAddon, loaded: MockConfigEntry
) -> None:
    speeds = ["Quiet", "Balanced", "Turbo", "Max", "Gentle"]
    select = "select.robot_fan_speed"
    assert hass.states.get(select).state == "Max"
    assert hass.states.get(select).attributes["options"] == speeds
    assert hass.states.get("vacuum.robot").attributes["fan_speed_list"] == speeds

    await addon.send(hass, {"devices": [{**VACUUM, "fan_speed": 105}]})
    assert hass.states.get(select).state == "Gentle"
    await addon.send(hass, {"devices": [{**VACUUM, "fan_speed": 108}]})
    assert hass.states.get(select).state == "Max Plus"

    target = {"entity_id": "vacuum.robot"}
    await hass.services.async_call(
        "vacuum", "set_fan_speed", {**target, "fan_speed": "Gentle"}, blocking=True
    )
    assert addon.posts[-1] == (f"/device/{DID}/set_fan_speed", {"level": 105})
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "vacuum", "set_fan_speed", {**target, "fan_speed": "Warp"}, blocking=True
        )


async def test_clean_rooms_accepts_yaml_numbers(
    hass: HomeAssistant, addon: FakeAddon, loaded: MockConfigEntry
) -> None:
    await hass.services.async_call(
        const.DOMAIN, "clean_rooms", {"did": 123, "segments": "16"}, blocking=True
    )
    assert addon.posts[-1] == (f"/device/{DID}/clean_rooms", {"segments": [16]})
