"""Shared entity base for Xiaomi vacuum platforms."""

from __future__ import annotations

from typing import Any, Dict

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, MAX_STATUS_FAILURES, UPDATE_SIGNAL
from .device_info import build_device_info, device_base_name
from .helpers import async_api_call


class XiaomiEntity(Entity):
    """Common behaviour for push-updated Xiaomi vacuum entities.

    Goes in front of the concrete HA entity base class (vacuum,
    sensor, camera, …). It reads device state from ``hass.data`` on every
    UPDATE_SIGNAL, exposes consistent device info, and posts commands to the
    add-on over HTTP.
    """

    _attr_should_poll = False
    _attr_has_entity_name = True
    # Whether the entity says something useful while the status can't be read.
    _needs_status = True

    def __init__(self, did: str, device: Dict[str, Any]) -> None:
        self._did = did
        self._base_name = device_base_name(did, device)

    @property
    def _device(self) -> Dict[str, Any] | None:
        return self.hass.data.get(DOMAIN, {}).get("devices", {}).get(self._did)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, UPDATE_SIGNAL, self._handle_update)
        )
        self._handle_update()

    @callback
    def _handle_update(self) -> None:
        device = self._device
        self._attr_available = (
            device is not None
            and self.hass.data[DOMAIN].get("connected", False)
            and not (
                self._needs_status and device.get("failures", 0) >= MAX_STATUS_FAILURES
            )
        )
        self.async_write_ha_state()

    @property
    def device_info(self) -> DeviceInfo:
        return build_device_info(self._did, self._device or {}, self._base_name)

    @property
    def _base_http(self) -> str:
        runtime = self.hass.data.get(DOMAIN, {}).get("runtime", {})
        base_http = runtime.get("base_http")
        if not base_http:
            raise HomeAssistantError("Xiaomi server base URL is unavailable")
        return base_http

    async def _command(self, action: str, payload: Any = None) -> Dict[str, Any]:
        return await async_api_call(
            self.hass,
            f"{self._base_http}/device/{self._did}/{action}",
            payload=payload,
            error_context=f"Command {action} for {self._base_name}",
        )
