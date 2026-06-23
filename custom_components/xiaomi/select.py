"""Select entities for Xiaomi Home vacuums: fan speed and room cleaning."""

from __future__ import annotations

from typing import Any, Callable, Dict, List

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, FAN_SPEED_TO_LEVEL, LEVEL_TO_FAN_SPEED, UPDATE_SIGNAL
from .entity import XiaomiEntity


def _has_rooms(device: Dict[str, Any]) -> bool:
    return bool(device.get("rooms"))


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    added: set[str] = set()

    # (key, class, gate) — the room select is only created once the vacuum has
    # reported rooms, so it never exists with an empty option list (which would
    # make the select.select_first/next/last helpers divide by zero). It is
    # added later automatically when rooms appear, via the UPDATE_SIGNAL re-run.
    specs: tuple[
        tuple[str, type[SelectEntity], Callable[[Dict[str, Any]], bool]], ...
    ] = (
        ("fan_speed", XiaomiFanSpeedSelect, lambda _device: True),
        ("clean_room", XiaomiRoomSelect, _has_rooms),
    )

    @callback
    def _maybe_add_entities() -> None:
        new_entities: list[SelectEntity] = []
        store: Dict[str, Any] = hass.data.get(DOMAIN, {})
        for did, device in store.get("devices", {}).items():
            for key, cls, gate in specs:
                uid = f"{did}-{key}"
                if uid in added or not gate(device):
                    continue
                added.add(uid)
                new_entities.append(cls(did, device))
        if new_entities:
            async_add_entities(new_entities)

    _maybe_add_entities()
    entry.async_on_unload(
        async_dispatcher_connect(hass, UPDATE_SIGNAL, _maybe_add_entities)
    )


class XiaomiFanSpeedSelect(XiaomiEntity, SelectEntity):
    """Dropdown that reflects and sets the vacuum's fan power."""

    _attr_name = "Fan Speed"
    _attr_icon = "mdi:fan"
    _attr_options = list(FAN_SPEED_TO_LEVEL)

    def __init__(self, did: str, device: Dict[str, Any]) -> None:
        super().__init__(did, device)
        self._attr_unique_id = f"{did}-fan_speed"

    @property
    def current_option(self) -> str | None:
        device = self._device or {}
        level = device.get("fan_speed")
        if level is None:
            return None
        # Unknown numeric level -> None so HA shows it as unset rather than an
        # option that isn't in the list.
        return LEVEL_TO_FAN_SPEED.get(level)

    async def async_select_option(self, option: str) -> None:
        level = FAN_SPEED_TO_LEVEL.get(option)
        if level is None:
            return
        await self._command("set_fan_speed", {"level": level})


class XiaomiRoomSelect(XiaomiEntity, SelectEntity):
    """Dropdown of the vacuum's rooms; selecting one cleans that room.

    This is a momentary *action* select, not persistent state: it has no
    selected value (``current_option`` is always ``None``), so picking a room
    always starts a clean — including the same room twice in a row.
    """

    _attr_name = "Clean Room"
    _attr_icon = "mdi:floor-plan"
    _attr_current_option = None

    def __init__(self, did: str, device: Dict[str, Any]) -> None:
        super().__init__(did, device)
        self._attr_unique_id = f"{did}-clean_room"

    def _room_map(self) -> Dict[str, int]:
        """Map each option label to its room segment id.

        Labels are the Mi Home room names, with a ``Room <id>`` fallback for
        unnamed rooms; duplicate names are disambiguated with the segment id so
        every room stays independently selectable (HA requires unique options).
        """
        rooms = (self._device or {}).get("rooms") or []
        base: Dict[int, str] = {}
        for room in rooms:
            seg = room.get("segment_id")
            if seg is None:
                continue
            base[seg] = room.get("name") or f"Room {seg}"
        counts: Dict[str, int] = {}
        for label in base.values():
            counts[label] = counts.get(label, 0) + 1
        mapping: Dict[str, int] = {}
        for seg, label in base.items():
            if counts[label] > 1:
                label = f"{label} ({seg})"
            mapping[label] = seg
        return mapping

    @property
    def options(self) -> List[str]:
        return list(self._room_map())

    async def async_select_option(self, option: str) -> None:
        segment = self._room_map().get(option)
        if segment is None:
            return
        await self._command("clean_rooms", {"segments": [segment]})
        # Momentary: revert the dropdown to "no selection" after firing.
        self.async_write_ha_state()
