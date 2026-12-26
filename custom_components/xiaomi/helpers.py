"""Shared helper functions for the Xiaomi Home integration."""

from __future__ import annotations

import asyncio
from typing import Any, Dict

import aiohttp
from yarl import URL

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util.json import json_loads

from .const import CONF_API_TOKEN, DOMAIN

# Default timeout for HTTP requests in seconds
HTTP_TIMEOUT = 30
# A login takes several requests to the Xiaomi cloud
LOGIN_TIMEOUT = 95


class XiaomiApiError(HomeAssistantError):
    """A request to the add-on failed. ``status`` is None if it got no answer."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def normalize_ws_url(url: str) -> str:
    """Return the websocket URL, completed with the ``/ws`` path if it has none.

    Raises ``ValueError`` if it is not a URL of a server.
    """
    parsed = URL(url.strip())
    scheme = {"ws": "ws", "http": "ws", "wss": "wss", "https": "wss"}.get(parsed.scheme)
    if scheme is None or not parsed.host:
        raise ValueError(f"not a websocket URL: {url}")
    if parsed.path in ("", "/"):
        parsed = parsed.with_path("/ws")
    return str(parsed.with_scheme(scheme))


def http_base(ws_url: str) -> str:
    """Convert ws://host:port/ws -> http://host:port (wss -> https)."""
    url = URL(normalize_ws_url(ws_url))
    scheme = "https" if url.scheme == "wss" else "http"
    return str(url.with_scheme(scheme).with_query(None).parent).rstrip("/")


def auth_headers(api_token: str | None) -> Dict[str, str]:
    """Return the headers for the add-on's optional API token."""
    return {"Authorization": f"Bearer {api_token}"} if api_token else {}


async def async_request(
    hass: HomeAssistant,
    method: str,
    url: str,
    *,
    api_token: str | None,
    payload: Any = None,
    params: Dict[str, str] | None = None,
    error_context: str = "Request",
    timeout: float = HTTP_TIMEOUT,
) -> bytes:
    """Send a request to the add-on and return the body of the answer.

    Raises ``XiaomiApiError`` on timeout, transport error, or any HTTP status
    >= 400.
    """
    session = async_get_clientsession(hass)
    try:
        async with (
            asyncio.timeout(timeout),
            session.request(
                method,
                url,
                json=payload,
                params=params,
                headers=auth_headers(api_token),
            ) as resp,
        ):
            if resp.status == 401:
                raise XiaomiApiError(
                    f"{error_context} failed: the Xiaomi add-on did not accept the API "
                    "token; reconfigure the integration with the add-on's api_token",
                    resp.status,
                )
            if resp.status >= 400:
                detail = await resp.text()
                raise XiaomiApiError(
                    f"{error_context} failed ({resp.status}): {detail or 'unknown error'}",
                    resp.status,
                )
            return await resp.read()
    except TimeoutError as err:
        raise XiaomiApiError(f"{error_context} timed out after {timeout}s") from err
    except aiohttp.ClientError as err:
        raise XiaomiApiError(f"{error_context} failed: {err}") from err


def _parse(body: bytes) -> Dict[str, Any]:
    """Parse a JSON body; an empty or invalid one counts as an empty dict."""
    try:
        return json_loads(body) or {}  # type: ignore[return-value]
    except ValueError:
        return {}


async def async_api_json(
    hass: HomeAssistant, method: str, url: str, **kwargs: Any
) -> Dict[str, Any]:
    """Like ``async_request``, for JSON answers."""
    return _parse(await async_request(hass, method, url, **kwargs))


def _token(hass: HomeAssistant) -> str | None:
    return hass.data.get(DOMAIN, {}).get(CONF_API_TOKEN)


async def async_api_call(
    hass: HomeAssistant, url: str, *, method: str = "post", **kwargs: Any
) -> Dict[str, Any]:
    """Call the add-on with the API token of the config entry."""
    return await async_api_json(hass, method, url, api_token=_token(hass), **kwargs)


async def async_api_image(
    hass: HomeAssistant, url: str, *, error_context: str = "Map request"
) -> bytes:
    """Fetch raw image bytes (the rendered vacuum map PNG) from the add-on."""
    return await async_request(
        hass, "get", url, api_token=_token(hass), error_context=error_context
    )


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
