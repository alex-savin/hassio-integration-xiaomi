"""Vacuum entity for Xiaomi Home robot vacuums."""

from __future__ import annotations

from typing import Any, Dict

from homeassistant.components.vacuum import (
    StateVacuumEntity,
    VacuumActivity,
    VacuumEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, UPDATE_SIGNAL
from .entity import XiaomiEntity

# Named fan speeds mapped to miio/Roborock custom-mode levels. Values vary by
# model; these cover the common Roborock set and degrade gracefully (an unknown
# numeric speed is surfaced as its raw string).
FAN_SPEED_TO_LEVEL = {
    "quiet": 101,
    "balanced": 102,
    "turbo": 103,
    "max": 104,
    "max_plus": 105,
}
LEVEL_TO_FAN_SPEED = {level: name for name, level in FAN_SPEED_TO_LEVEL.items()}

_ACTIVITY = {
    "cleaning": VacuumActivity.CLEANING,
    "returning": VacuumActivity.RETURNING,
    "docked": VacuumActivity.DOCKED,
    "paused": VacuumActivity.PAUSED,
    "error": VacuumActivity.ERROR,
    "idle": VacuumActivity.IDLE,
}


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    added: set[str] = set()

    @callback
    def _maybe_add_entities() -> None:
        new_entities: list[XiaomiVacuum] = []
        store: Dict[str, Any] = hass.data.get(DOMAIN, {})
        for did, device in store.get("devices", {}).items():
            if did in added:
                continue
            added.add(did)
            new_entities.append(XiaomiVacuum(did, device))
        if new_entities:
            async_add_entities(new_entities)

    _maybe_add_entities()
    entry.async_on_unload(
        async_dispatcher_connect(hass, UPDATE_SIGNAL, _maybe_add_entities)
    )


class XiaomiVacuum(XiaomiEntity, StateVacuumEntity):
    # The vacuum is the primary entity, so it inherits the device's own name.
    _attr_name = None
    _attr_fan_speed_list = list(FAN_SPEED_TO_LEVEL)
    _attr_supported_features = (
        VacuumEntityFeature.START
        | VacuumEntityFeature.STOP
        | VacuumEntityFeature.PAUSE
        | VacuumEntityFeature.RETURN_HOME
        | VacuumEntityFeature.FAN_SPEED
        | VacuumEntityFeature.LOCATE
        | VacuumEntityFeature.STATE
        | VacuumEntityFeature.BATTERY
        | VacuumEntityFeature.SEND_COMMAND
    )

    def __init__(self, did: str, device: Dict[str, Any]) -> None:
        super().__init__(did, device)
        self._attr_unique_id = did

    @property
    def activity(self) -> VacuumActivity | None:
        device = self._device
        if not device:
            return None
        state = device.get("state")
        if state in _ACTIVITY:
            return _ACTIVITY[state]
        if device.get("cleaning"):
            return VacuumActivity.CLEANING
        return VacuumActivity.IDLE

    @property
    def battery_level(self) -> int | None:
        device = self._device or {}
        return device.get("battery")

    @property
    def fan_speed(self) -> str | None:
        device = self._device or {}
        level = device.get("fan_speed")
        if level is None:
            return None
        return LEVEL_TO_FAN_SPEED.get(level, str(level))

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        device = self._device or {}
        return {
            "did": self._did,
            "model": device.get("model"),
            "online": device.get("online"),
            "raw_state": device.get("state"),
            "rooms": device.get("rooms"),
        }

    async def async_start(self) -> None:
        await self._command("start")

    async def async_stop(self, **kwargs: Any) -> None:
        await self._command("stop")

    async def async_pause(self) -> None:
        await self._command("pause")

    async def async_return_to_base(self, **kwargs: Any) -> None:
        await self._command("dock")

    async def async_locate(self, **kwargs: Any) -> None:
        await self._command("locate")

    async def async_set_fan_speed(self, fan_speed: str, **kwargs: Any) -> None:
        level = FAN_SPEED_TO_LEVEL.get(fan_speed)
        if level is None:
            try:
                level = int(fan_speed)
            except (TypeError, ValueError):
                return
        await self._command("set_fan_speed", {"level": level})

    async def async_send_command(
        self,
        command: str,
        params: dict | list | None = None,
        **kwargs: Any,
    ) -> None:
        await self._command("rpc", {"method": command, "params": params})
