"""Xiaomi Home websocket integration with push-updated entities."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.typing import ConfigType
import homeassistant.helpers.config_validation as cv

from .cards import async_register_cards
from .const import (
    CONF_API_TOKEN,
    CONF_DEVICE_ID,
    CONF_PASSWORD,
    CONF_REGION,
    CONF_USERNAME,
    CONF_WS_URL,
    DOMAIN,
    HTTP_LOGIN_REJECTED,
    MAP_SIGNAL,
    RECONNECT_DELAY,
    UPDATE_SIGNAL,
)
from .helpers import (
    LOGIN_TIMEOUT,
    XiaomiApiError,
    async_api_call,
    auth_headers,
    http_base,
    normalize_ws_url,
)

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


def _store_device(devices: Dict[str, Any], did: str, device: Dict[str, Any]) -> None:
    """Remember a vacuum's state, without losing it to a single failed poll."""
    last = devices.get(did, {})
    if device.get("error") and not device.get("state"):
        device = {**last, **device, "failures": last.get("failures", 0) + 1}
    elif last.get("rooms") and not device.get("rooms"):
        # The rooms can't be read while cleaning.
        device = {**device, "rooms": last["rooms"]}
    devices[did] = device


def _update_state(
    hass: HomeAssistant, entry: ConfigEntry, payload: str | bytes
) -> None:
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

    # The add-on lost its login, e.g. because the password was changed. Setting up
    # again sends the credentials, and asks the user if they are refused.
    if msg_type == "auth_status":
        if not data.get("authenticated") and entry.state is ConfigEntryState.LOADED:
            _LOGGER.warning("the add-on is not logged in to Xiaomi; reloading")
            hass.config_entries.async_schedule_reload(entry.entry_id)
        return

    if msg_type:
        return  # from a newer add-on

    # Otherwise this is a device snapshot.
    devices = data.get("devices") or []
    store = hass.data.setdefault(DOMAIN, {})
    device_store: Dict[str, Any] = store.setdefault("devices", {})
    dids = []
    for device in devices:
        did = device.get("did")
        if not did:
            continue
        _store_device(device_store, did, device)
        dids.append(did)
    store["timestamp"] = data.get("timestamp")

    if dids:
        _LOGGER.debug("updated vacuums from websocket", extra={"count": len(dids)})

    async_dispatcher_send(hass, UPDATE_SIGNAL)
    hass.bus.async_fire(f"{DOMAIN}_updated", {"payload": data})


def _set_connected(hass: HomeAssistant, connected: bool) -> None:
    """Make the entities (un)available with the connection to the add-on."""
    store = hass.data.get(DOMAIN)
    if store is None or store.get("connected") == connected:
        return
    store["connected"] = connected
    async_dispatcher_send(hass, UPDATE_SIGNAL)


async def _listen_ws(
    hass: HomeAssistant, entry: ConfigEntry, ws_url: str, api_token: str | None
) -> None:
    import websockets  # imported lazily to keep HA startup quick

    warned = False
    while True:
        try:
            async with websockets.connect(
                ws_url, additional_headers=auth_headers(api_token)
            ) as websocket:
                _LOGGER.info("connected to the Xiaomi add-on at %s", ws_url)
                warned = False
                _set_connected(hass, True)
                async for message in websocket:
                    _update_state(hass, entry, message)
            reason = "closed by the add-on"
        except Exception as err:  # broad catch to allow retries
            reason = str(err) or type(err).__name__
        _set_connected(hass, False)
        # Once per outage, not on every attempt.
        _LOGGER.log(
            logging.DEBUG if warned else logging.WARNING,
            "no connection to the Xiaomi add-on (%s); retrying every %s seconds",
            reason,
            RECONNECT_DELAY,
        )
        warned = True
        await asyncio.sleep(RECONNECT_DELAY)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    # YAML not supported; use config flow.
    await async_register_cards(hass)
    return True


async def _async_log_in(
    hass: HomeAssistant, entry: ConfigEntry, base_http: str
) -> None:
    """Make sure that the add-on is logged in to Xiaomi."""
    status = await async_api_call(
        hass,
        f"{base_http}/auth/status",
        method="get",
        error_context="Reaching the Xiaomi add-on",
    )
    if status.get("authenticated"):
        return
    # Don't log in again while a code is awaited: that would send another one.
    if not status.get("requires_2fa"):
        try:
            status = await async_api_call(
                hass,
                f"{base_http}/auth/config",
                payload={
                    "username": entry.data[CONF_USERNAME],
                    "password": entry.data[CONF_PASSWORD],
                    "region": entry.data.get(CONF_REGION),
                    "device_id": entry.data.get(CONF_DEVICE_ID),
                },
                error_context="Logging in to Xiaomi",
                timeout=LOGIN_TIMEOUT,
            )
        except XiaomiApiError as err:
            if err.status == HTTP_LOGIN_REJECTED:
                raise ConfigEntryAuthFailed(str(err)) from err
            raise
    if status.get("requires_2fa"):
        raise ConfigEntryAuthFailed("Xiaomi asks for a verification code")


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ws_url = normalize_ws_url(entry.data[CONF_WS_URL])
    base_http = http_base(ws_url)
    api_token: str | None = entry.data.get(CONF_API_TOKEN)
    store = hass.data.setdefault(DOMAIN, {})
    store[CONF_API_TOKEN] = api_token

    try:
        await _async_log_in(hass, entry, base_http)
    except XiaomiApiError as err:
        raise ConfigEntryNotReady(str(err)) from err

    # Home Assistant cancels the task when it unloads the entry or stops.
    task = entry.async_create_background_task(
        hass, _listen_ws(hass, entry, ws_url, api_token), name="xiaomi_websocket"
    )
    store["runtime"] = {"task": task, "base_http": base_http}

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    _register_services(hass, base_http)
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
                vol.Required("did"): cv.string,
                vol.Required("segments"): vol.All(cv.ensure_list, [vol.Coerce(int)]),
                vol.Optional("repeat"): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=3)
                ),
            }
        ),
    )
    svc.async_register(
        DOMAIN,
        "set_fan_speed",
        handle_set_fan_speed,
        schema=vol.Schema(
            {vol.Required("did"): cv.string, vol.Required("level"): vol.Coerce(int)}
        ),
    )
    svc.async_register(
        DOMAIN,
        "send_command",
        handle_send_command,
        schema=vol.Schema(
            {
                vol.Required("did"): cv.string,
                vol.Required("method"): cv.string,
                vol.Optional("params"): object,
            }
        ),
    )
    svc.async_register(
        DOMAIN,
        "refresh_map",
        handle_refresh_map,
        schema=vol.Schema({vol.Required("did"): cv.string}),
    )
    svc.async_register(
        DOMAIN, "refresh_devices", handle_refresh_devices, schema=vol.Schema({})
    )


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        hass.data[DOMAIN]["runtime"]["task"].cancel()
        for service in SERVICES:
            hass.services.async_remove(DOMAIN, service)
        hass.data.pop(DOMAIN, None)

    return unload_ok
