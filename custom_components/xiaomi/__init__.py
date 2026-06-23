"""Xiaomi Home websocket integration with push-updated entities."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from typing import Any, Dict

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.typing import ConfigType
import homeassistant.helpers.config_validation as cv

from .const import (
    CONF_DEVICE_ID,
    CONF_PASSWORD,
    CONF_REGION,
    CONF_USERNAME,
    CONF_WS_URL,
    DOMAIN,
    MAP_SIGNAL,
    RECONNECT_DELAY,
    UPDATE_SIGNAL,
)
from .helpers import async_api_call

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    "vacuum",
    "camera",
    "sensor",
    "binary_sensor",
    "button",
    "select",
]

# Service names registered by this integration, used for cleanup on unload.
SERVICES = (
    "clean_rooms",
    "set_fan_speed",
    "send_command",
    "refresh_map",
    "refresh_devices",
)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


def _update_state(hass: HomeAssistant, payload: str) -> None:
    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        _LOGGER.debug("dropping non-JSON payload", extra={"payload": payload[:200]})
        return

    msg_type = data.get("type")

    # Command progress events.
    if msg_type == "command_status":
        did = data.get("did")
        status_entry = {
            "did": did,
            "command": data.get("command"),
            "status": data.get("status"),
            "message": data.get("message"),
            "time": data.get("time"),
        }
        store = hass.data.setdefault(DOMAIN, {})
        last = store.setdefault("last_command_status", {})
        if did:
            last[did] = status_entry
        hass.bus.async_fire(f"{DOMAIN}_command_status", status_entry)
        async_dispatcher_send(hass, UPDATE_SIGNAL)
        return

    # Live map frame notifications (the PNG itself is fetched over HTTP).
    if msg_type == "map_frame":
        did = data.get("did")
        store = hass.data.setdefault(DOMAIN, {})
        maps = store.setdefault("maps", {})
        if did:
            maps[did] = {
                "seq": data.get("seq"),
                "robot": data.get("robot"),
                "time": data.get("time"),
            }
            async_dispatcher_send(hass, MAP_SIGNAL, did)
        return

    # Otherwise this is a device snapshot.
    devices = data.get("devices") or []
    store: Dict[str, Any] = hass.data.setdefault(DOMAIN, {})
    device_store: Dict[str, Any] = store.setdefault("devices", {})
    dids = []
    for device in devices:
        did = device.get("did")
        if not did:
            continue
        device_store[did] = device
        dids.append(did)
    store["timestamp"] = data.get("timestamp")

    if dids:
        _LOGGER.debug("updated vacuums from websocket", extra={"count": len(dids)})

    async_dispatcher_send(hass, UPDATE_SIGNAL)
    hass.bus.async_fire(f"{DOMAIN}_updated", {"payload": data})


async def _listen_ws(
    hass: HomeAssistant, ws_url: str, stop_event: asyncio.Event
) -> None:
    import websockets  # imported lazily to keep HA startup quick

    while not stop_event.is_set():
        try:
            async with websockets.connect(ws_url) as websocket:
                _LOGGER.info("connected to Xiaomi websocket", extra={"url": ws_url})
                async for message in websocket:
                    _update_state(hass, message)
        except asyncio.CancelledError:
            raise
        except websockets.exceptions.ConnectionClosedOK as err:
            _LOGGER.info(
                "websocket closed cleanly; retrying",
                extra={"code": err.code, "reason": err.reason},
            )
        except websockets.exceptions.ConnectionClosedError as err:
            _LOGGER.warning(
                "websocket connection closed unexpectedly; retrying",
                extra={"code": err.code, "reason": err.reason},
            )
        except Exception as err:  # broad catch to allow retries
            _LOGGER.warning("websocket connection dropped; retrying", exc_info=err)
        # Back off before reconnecting, but wake immediately if asked to stop.
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop_event.wait(), timeout=RECONNECT_DELAY)


def _http_base(ws_url: str) -> str:
    """Convert ws://host:port/ws -> http://host:port (wss -> https)."""
    return (
        ws_url.replace("wss://", "https://")
        .replace("ws://", "http://")
        .rsplit("/", 1)[0]
    )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    # YAML not supported; use config flow.
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ws_url: str = entry.data[CONF_WS_URL]
    stop_event: asyncio.Event = asyncio.Event()

    creds_payload = {
        "username": entry.data[CONF_USERNAME],
        "password": entry.data[CONF_PASSWORD],
        "region": entry.data.get(CONF_REGION),
        "device_id": entry.data.get(CONF_DEVICE_ID),
    }
    base_http = _http_base(ws_url)

    try:
        status = await async_api_call(
            hass,
            f"{base_http}/auth/status",
            method="get",
            error_context="Reaching Xiaomi server",
        )
    except HomeAssistantError as err:
        raise ConfigEntryNotReady(f"Cannot reach Xiaomi server at {base_http}") from err

    if not status.get("authenticated"):
        try:
            await async_api_call(
                hass,
                f"{base_http}/auth/config",
                payload=creds_payload,
                error_context="Configuring Xiaomi server",
            )
        except HomeAssistantError as err:
            raise ConfigEntryNotReady(
                f"Cannot configure Xiaomi server at {base_http}"
            ) from err

    task = hass.async_create_background_task(
        _listen_ws(hass, ws_url, stop_event), name="xiaomi_websocket"
    )

    hass.data.setdefault(DOMAIN, {})["runtime"] = {
        "stop_event": stop_event,
        "task": task,
        "base_http": base_http,
    }

    async def _stop_ws(event: Any) -> None:
        stop_event.set()
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _stop_ws)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    _register_services(hass, base_http)

    _LOGGER.info("Xiaomi websocket listener starting", extra={"url": ws_url})
    return True


def _register_services(hass: HomeAssistant, base_http: str) -> None:
    """Register HA services for parameterized vacuum commands."""

    async def _post(url: str, payload: Any = None) -> Dict[str, Any]:
        return await async_api_call(hass, url, payload=payload)

    async def handle_clean_rooms(call: ServiceCall) -> None:
        did = call.data["did"]
        payload: Dict[str, Any] = {"segments": call.data["segments"]}
        if "repeat" in call.data:
            payload["repeat"] = call.data["repeat"]
        await _post(f"{base_http}/device/{did}/clean_rooms", payload)

    async def handle_set_fan_speed(call: ServiceCall) -> None:
        did = call.data["did"]
        await _post(
            f"{base_http}/device/{did}/set_fan_speed", {"level": call.data["level"]}
        )

    async def handle_send_command(call: ServiceCall) -> None:
        did = call.data["did"]
        payload: Dict[str, Any] = {"method": call.data["method"]}
        if "params" in call.data:
            payload["params"] = call.data["params"]
        await _post(f"{base_http}/device/{did}/rpc", payload)

    async def handle_refresh_map(call: ServiceCall) -> None:
        did = call.data["did"]
        await _post(f"{base_http}/device/{did}/refresh_map")

    async def handle_refresh_devices(call: ServiceCall) -> None:
        await _post(f"{base_http}/auth/refresh_devices")

    svc = hass.services

    svc.async_register(
        DOMAIN,
        "clean_rooms",
        handle_clean_rooms,
        schema=vol.Schema(
            {
                vol.Required("did"): str,
                vol.Required("segments"): [int],
                vol.Optional("repeat"): vol.All(int, vol.Range(min=1, max=3)),
            }
        ),
    )
    svc.async_register(
        DOMAIN,
        "set_fan_speed",
        handle_set_fan_speed,
        schema=vol.Schema({vol.Required("did"): str, vol.Required("level"): int}),
    )
    svc.async_register(
        DOMAIN,
        "send_command",
        handle_send_command,
        schema=vol.Schema(
            {
                vol.Required("did"): str,
                vol.Required("method"): str,
                vol.Optional("params"): object,
            }
        ),
    )
    svc.async_register(
        DOMAIN,
        "refresh_map",
        handle_refresh_map,
        schema=vol.Schema({vol.Required("did"): str}),
    )
    svc.async_register(
        DOMAIN, "refresh_devices", handle_refresh_devices, schema=vol.Schema({})
    )


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    runtime = hass.data.get(DOMAIN, {}).get("runtime")
    if runtime:
        runtime["stop_event"].set()
        runtime["task"].cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await runtime["task"]

    for service in SERVICES:
        hass.services.async_remove(DOMAIN, service)

    if unload_ok:
        hass.data.pop(DOMAIN, None)

    return unload_ok
