"""Shared helper functions for the Xiaomi Home integration."""

from __future__ import annotations

from typing import Any, Dict

import aiohttp
import async_timeout

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

# Default timeout for HTTP requests in seconds
HTTP_TIMEOUT = 30
# Map renders can be ~150 KB; allow a little longer.
IMAGE_TIMEOUT = 30


async def async_api_call(
    hass: HomeAssistant,
    url: str,
    *,
    method: str = "post",
    payload: Any = None,
    error_context: str = "Request",
) -> Dict[str, Any]:
    """Call the Xiaomi add-on using Home Assistant's shared aiohttp session.

    Returns the parsed JSON body, or an empty dict when the body is empty or not
    valid JSON. Raises ``HomeAssistantError`` on timeout, transport error, or any
    HTTP status >= 400.
    """
    session = async_get_clientsession(hass)
    try:
        async with async_timeout.timeout(HTTP_TIMEOUT):
            if method == "get":
                resp = await session.get(url)
            elif payload is not None:
                resp = await session.post(url, json=payload)
            else:
                resp = await session.post(url)
            if resp.status >= 400:
                detail = await resp.text()
                raise HomeAssistantError(
                    f"{error_context} failed ({resp.status}): {detail or 'unknown error'}"
                )
            try:
                return await resp.json(content_type=None)
            except ValueError:
                return {}
    except TimeoutError as err:
        raise HomeAssistantError(
            f"{error_context} timed out after {HTTP_TIMEOUT}s"
        ) from err
    except aiohttp.ClientError as err:
        raise HomeAssistantError(f"{error_context} failed: {err}") from err


async def async_api_image(
    hass: HomeAssistant, url: str, *, error_context: str = "Map request"
) -> bytes:
    """Fetch raw image bytes (the rendered vacuum map PNG) from the add-on."""
    session = async_get_clientsession(hass)
    try:
        async with async_timeout.timeout(IMAGE_TIMEOUT):
            resp = await session.get(url)
            if resp.status >= 400:
                detail = await resp.text()
                raise HomeAssistantError(
                    f"{error_context} failed ({resp.status}): {detail or 'unknown error'}"
                )
            return await resp.read()
    except TimeoutError as err:
        raise HomeAssistantError(
            f"{error_context} timed out after {IMAGE_TIMEOUT}s"
        ) from err
    except aiohttp.ClientError as err:
        raise HomeAssistantError(f"{error_context} failed: {err}") from err


def status_object(device: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a vacuum's raw get_status reply into a single dict.

    The add-on forwards the cloud's raw ``status`` field, which may be a list
    with one object or a bare object. Returns an empty dict when unavailable.
    """
    raw = device.get("status")
    if isinstance(raw, list):
        raw = raw[0] if raw else None
    if isinstance(raw, dict):
        return raw
    return {}
