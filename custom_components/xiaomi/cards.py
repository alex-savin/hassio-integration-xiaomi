"""The dashboard cards that come with the integration, and the map they draw."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Dict

import voluptuous as vol

from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.loader import async_get_integration
import homeassistant.helpers.config_validation as cv

from .const import DOMAIN, MAP_SIGNAL
from .helpers import XiaomiApiError, async_api_call

CARDS_FILE = "xiaomi-cards.js"
CARDS_URL = f"/{DOMAIN}/{CARDS_FILE}"

# Add-ons before 1.2.0 don't know the map as shapes, and refuse to GET it
HTTP_NOT_SUPPORTED = 405


async def async_register_cards(hass: HomeAssistant) -> None:
    """Make the cards available in every dashboard, without a resource entry."""
    path = Path(__file__).parent / "frontend" / CARDS_FILE
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARDS_URL, str(path), True)]
    )
    # Browsers cache the file, so its address changes with every version.
    integration = await async_get_integration(hass, DOMAIN)
    add_extra_js_url(hass, f"{CARDS_URL}?v={integration.version}")
    websocket_api.async_register_command(hass, ws_subscribe_map)


async def _async_get_map(hass: HomeAssistant, did: str) -> Dict[str, Any]:
    """Return the map as shapes, or why there is none."""
    base_http = hass.data.get(DOMAIN, {}).get("runtime", {}).get("base_http")
    if not base_http:
        return {"error": "no_map"}
    try:
        return await async_api_call(
            hass,
            f"{base_http}/device/{did}/map.json",
            method="get",
            error_context="Map request",
        )
    except XiaomiApiError as err:
        old = err.status == HTTP_NOT_SUPPORTED
        return {"error": "old_app" if old else "no_map"}


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/subscribe_map",
        vol.Required("entity_id"): cv.entity_id,
    }
)
@callback
def ws_subscribe_map(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: Dict[str, Any],
) -> None:
    """Send the map of a vacuum now, and again whenever it changes."""
    entity_id = msg["entity_id"]
    if not connection.user.permissions.check_entity(entity_id, POLICY_READ):
        raise Unauthorized(entity_id=entity_id)
    entity = er.async_get(hass).async_get(entity_id)
    if entity is None or entity.platform != DOMAIN or entity.domain != "vacuum":
        connection.send_error(
            msg["id"], websocket_api.ERR_NOT_FOUND, "Not a vacuum of this integration"
        )
        return
    did = entity.unique_id
    changed = asyncio.Event()
    changed.set()

    @callback
    def _handle_map(changed_did: str) -> None:
        if changed_did == did:
            changed.set()

    async def _send_maps() -> None:
        # Maps that change while one is being fetched are sent as one.
        while True:
            await changed.wait()
            changed.clear()
            data = await _async_get_map(hass, did)
            connection.send_event(msg["id"], data)

    remove_listener = async_dispatcher_connect(hass, MAP_SIGNAL, _handle_map)
    task = hass.async_create_background_task(_send_maps(), f"{DOMAIN}_map_{did}")

    @callback
    def _unsubscribe() -> None:
        remove_listener()
        task.cancel()

    connection.subscriptions[msg["id"]] = _unsubscribe
    connection.send_result(msg["id"])
