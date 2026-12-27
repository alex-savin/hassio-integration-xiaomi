"""A fake add-on that the integration talks to over HTTP and a websocket."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from typing import Any

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.xiaomi import const

DID = "123"
VACUUM: dict[str, Any] = {
    "did": DID,
    "name": "Robot",
    "model": "roborock.vacuum.s5e",
    "online": True,
    "state": "docked",
    "cleaning": False,
    "battery": 100,
    "fan_speed": 104,
    "rooms": [{"segment_id": 16, "name": "Kitchen"}],
}


class FakeAddon:
    """Answers like the add-on and records the requests."""

    def __init__(self) -> None:
        self.authenticated = True
        self.requires_2fa = False
        self.login_status = 200
        self.login_needs_code = False
        self.token: str | None = None
        self.posts: list[tuple[str, Any]] = []
        self.sockets: list[web.WebSocketResponse] = []
        self.url = ""
        self.map: web.Response | dict[str, Any] = web.Response(status=503)
        self.map_requests = 0

    async def handle(self, request: web.Request) -> web.StreamResponse:
        if (
            self.token
            and request.headers.get("Authorization") != f"Bearer {self.token}"
        ):
            return web.Response(status=401)
        path = request.path
        if path == "/ws":
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            self.sockets.append(ws)
            await ws.send_json(
                {"type": "auth_status", "authenticated": self.authenticated}
            )
            await ws.send_json({"devices": [VACUUM]})
            async for _ in ws:
                pass
            return ws
        if path == "/auth/status":
            return web.json_response(
                {
                    "authenticated": self.authenticated,
                    "requires_2fa": self.requires_2fa,
                }
            )
        if path == f"/device/{DID}/map.json":
            self.map_requests += 1
            if isinstance(self.map, dict):
                return web.json_response(self.map)
            return web.Response(status=self.map.status)
        body = await request.json() if request.can_read_body else None
        self.posts.append((request.path_qs, body))
        if path == "/auth/config":
            if self.login_status != 200:
                return web.Response(status=self.login_status, text="auth failed")
            self.requires_2fa = self.login_needs_code
            self.authenticated = not self.login_needs_code
            return web.json_response({"requires_2fa": self.login_needs_code})
        if path == "/auth/verify":
            if request.query["code"] != "12 34&5":
                return web.Response(status=400, text="verify failed")
            self.authenticated, self.requires_2fa = True, False
        return web.json_response({"status": "ok"})

    def paths(self) -> list[str]:
        return [path for path, _ in self.posts]

    async def send(self, hass: HomeAssistant, message: dict[str, Any]) -> None:
        await self.sockets[-1].send_json(message)
        await settle(hass)


async def settle(hass: HomeAssistant) -> None:
    """Let messages arrive; they come over a real socket."""
    for _ in range(5):
        await asyncio.sleep(0.02)
        await hass.async_block_till_done()


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from custom_components."""


@pytest.fixture
async def addon(socket_enabled: None) -> AsyncGenerator[FakeAddon]:
    fake = FakeAddon()
    app = web.Application()
    app.router.add_route("*", "/{path:.*}", fake.handle)
    server = TestServer(app)
    await server.start_server()
    fake.url = f"ws://127.0.0.1:{server.port}/ws"
    yield fake
    for ws in fake.sockets:
        await ws.close()
    await server.close()


@pytest.fixture
def entry(hass: HomeAssistant, addon: FakeAddon) -> MockConfigEntry:
    config_entry = MockConfigEntry(
        domain=const.DOMAIN,
        data={
            const.CONF_WS_URL: addon.url,
            const.CONF_USERNAME: "user",
            const.CONF_PASSWORD: "old",
            const.CONF_REGION: "de",
            const.CONF_DEVICE_ID: "device",
        },
    )
    config_entry.add_to_hass(hass)
    return config_entry


@pytest.fixture
async def loaded(
    hass: HomeAssistant, entry: MockConfigEntry
) -> AsyncGenerator[MockConfigEntry]:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await settle(hass)
    yield entry
    await hass.config_entries.async_unload(entry.entry_id)
