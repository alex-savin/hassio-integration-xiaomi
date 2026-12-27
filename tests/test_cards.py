"""What the dashboard cards get from the integration."""

from __future__ import annotations

import json
from typing import Any

import pytest
from aiohttp import web
from homeassistant.auth.models import User
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import (
    ClientSessionGenerator,
    WebSocketGenerator,
)

from custom_components.xiaomi import const
from custom_components.xiaomi.cards import CARDS_URL

from .conftest import DID, VACUUM, FakeAddon, settle

SUBSCRIBE = {"type": "xiaomi/subscribe_map", "entity_id": "vacuum.robot"}
MAP = {"seq": 1, "width": 10, "height": 5, "rooms": []}


async def test_cards_are_served(
    hass: HomeAssistant, loaded: MockConfigEntry, hass_client: ClientSessionGenerator
) -> None:
    urls = [u for u in hass.data[DATA_EXTRA_MODULE_URL].urls if CARDS_URL in u]
    with open("custom_components/xiaomi/manifest.json", encoding="utf-8") as file:
        version = json.load(file)["version"]
    assert urls == [f"{CARDS_URL}?v={version}"]
    response = await (await hass_client()).get(urls[0])
    assert response.status == 200
    assert "xiaomi-map-card" in await response.text()


async def test_cards_find_the_entities(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    registry = er.async_get(hass)
    for key in ("battery", "cleaning_area", "cleaning_time"):
        # The key of the translation must not change the names of the entities.
        entity = registry.async_get(f"sensor.robot_{key}")
        assert entity.translation_key == key
        name = hass.states.get(f"sensor.robot_{key}").attributes["friendly_name"]
        assert name == f"Robot {key.replace('_', ' ').title()}"


async def test_map_subscription(
    hass: HomeAssistant,
    addon: FakeAddon,
    loaded: MockConfigEntry,
    hass_ws_client: WebSocketGenerator,
) -> None:
    addon.map = MAP
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(SUBSCRIBE)
    result = await client.receive_json()
    assert result["success"]
    assert (await client.receive_json())["event"] == MAP

    await addon.send(hass, {"type": "map_frame", "did": "other", "seq": 1})
    addon.map = {**MAP, "seq": 2}
    await addon.send(hass, {"type": "map_frame", "did": DID, "seq": 2})
    assert (await client.receive_json())["event"]["seq"] == 2
    assert addon.map_requests == 2

    await client.send_json_auto_id(
        {"type": "unsubscribe_events", "subscription": result["id"]}
    )
    assert (await client.receive_json())["success"]
    await addon.send(hass, {"type": "map_frame", "did": DID, "seq": 3})
    assert addon.map_requests == 2


@pytest.mark.parametrize(("status", "error"), [(405, "old_app"), (503, "no_map")])
async def test_no_map(
    hass: HomeAssistant,
    addon: FakeAddon,
    loaded: MockConfigEntry,
    hass_ws_client: WebSocketGenerator,
    status: int,
    error: str,
) -> None:
    addon.map = web.Response(status=status)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(SUBSCRIBE)
    assert (await client.receive_json())["success"]
    assert (await client.receive_json())["event"] == {"error": error}

    # The subscription goes on, and also survives a reload of the integration.
    addon.map = MAP
    assert await hass.config_entries.async_reload(loaded.entry_id)
    await settle(hass)
    await addon.send(hass, {"type": "map_frame", "did": DID, "seq": 1})
    assert (await client.receive_json())["event"] == MAP


async def test_map_only_of_own_vacuums(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    hass_ws_client: WebSocketGenerator,
    hass_admin_user: User,
) -> None:
    client = await hass_ws_client(hass)
    for entity_id in ("vacuum.unknown", "sensor.robot_battery"):
        await client.send_json_auto_id({**SUBSCRIBE, "entity_id": entity_id})
        assert (await client.receive_json())["error"]["code"] == "not_found"

    hass_admin_user.groups = []  # no permissions
    await client.send_json_auto_id(SUBSCRIBE)
    assert (await client.receive_json())["error"]["code"] == "unauthorized"


@pytest.mark.parametrize(
    ("changes", "error", "hint"),
    [
        ({}, None, None),
        (
            {"state": "error", "status": [{"state": 12, "error_code": 5}]},
            "The main brush is stuck",
            "Turn the robot over and clear the brush.",
        ),
        (
            {"status": {"error_code": 250}},
            "Error 250",
            "The Xiaomi Home app can tell you more.",
        ),
        (
            {"state": "error"},
            "The robot has a problem",
            "The Xiaomi Home app can tell you more.",
        ),
    ],
)
async def test_error_texts(
    hass: HomeAssistant,
    addon: FakeAddon,
    loaded: MockConfigEntry,
    changes: dict[str, Any],
    error: str | None,
    hint: str | None,
) -> None:
    await addon.send(hass, {"devices": [{**VACUUM, **changes}]})
    attributes = hass.states.get("vacuum.robot").attributes
    assert (attributes["error"], attributes["error_hint"]) == (error, hint)


async def test_rooms(
    hass: HomeAssistant, addon: FakeAddon, loaded: MockConfigEntry
) -> None:
    rooms = [
        {"segment_id": 16, "name": "Kitchen", "last_cleaned": "2026-12-20T08:15:00Z"},
        {"segment_id": 17},
    ]
    for segment, name in ((16, "Kitchen"), (17, "Room 17"), (18, None), (None, None)):
        device = {**VACUUM, "rooms": rooms, "map": {"room": segment}}
        await addon.send(hass, {"devices": [device]})
        attributes = hass.states.get("vacuum.robot").attributes
        assert attributes["current_room"] == name
        assert attributes["rooms"] == rooms
    await addon.send(hass, {"devices": [VACUUM]})
    assert hass.states.get("vacuum.robot").attributes["current_room"] is None
    assert const.DOMAIN in hass.data
