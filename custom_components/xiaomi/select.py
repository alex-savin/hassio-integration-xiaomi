"""Select entities for Xiaomi Home vacuums: fan speed and room cleaning."""

from __future__ import annotations

from typing import Any, Callable, Dict, List

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import (
    DOMAIN,
    FAN_SPEED_TO_LEVEL,
    LEVEL_TO_FAN_SPEED,
    UPDATE_SIGNAL,
    fan_speed_options,
)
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
        tuple[
            str,
            type[XiaomiFanSpeedSelect | XiaomiRoomSelect],
            Callable[[Dict[str, Any]], bool],
        ],
        ...,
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

    def __init__(self, did: str, device: Dict[str, Any]) -> None:
        super().__init__(did, device)
        self._attr_unique_id = f"{did}-fan_speed"

    @property
    def options(self) -> List[str]:
        return fan_speed_options((self._device or {}).get("fan_speed"))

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


class XiaomiRoomSelect(XiaomiEntity, RestoreEntity, SelectEntity):
    """Dropdown of the vacuum's rooms that saves a default *target* room.

    Selecting a room only stores it (persisted across restarts) — it does
    **not** start a clean. Use the companion "Clean Target Room" button, or your
    own automation/script reading ``current_option``, to clean the saved room.
    The chosen room's segment id is mirrored into ``hass.data`` so the button can
    act on it without re-deriving the label->segment mapping.
    """

    _attr_name = "Target Room"
    _attr_icon = "mdi:floor-plan"

    def __init__(self, did: str, device: Dict[str, Any]) -> None:
        super().__init__(did, device)
        self._attr_unique_id = f"{did}-clean_room"
        self._selected: str | None = None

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

    @property
    def current_option(self) -> str | None:
        # Only report a saved room while it still exists in the current map, so
        # HA never shows a selected option that isn't in the option list.
        if self._selected and self._selected in self._room_map():
            return self._selected
        return None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # Restore the previously selected room across restarts. The select is
        # only created once the vacuum has reported rooms, so the map is already
        # populated here and the saved label can be validated.
        last = await self.async_get_last_state()
        if last and last.state in self._room_map():
            self._select(last.state)
            self.async_write_ha_state()

    async def async_select_option(self, option: str) -> None:
        # Save-only: store the chosen room as the default target. Cleaning is
        # triggered separately (Clean Target Room button, or an automation).
        if option not in self._room_map():
            return
        self._select(option)
        self.async_write_ha_state()

    def _select(self, option: str) -> None:
        """Record the chosen room and mirror its segment id into hass.data."""
        self._selected = option
        store = self.hass.data.setdefault(DOMAIN, {}).setdefault("target_room", {})
        segment = self._room_map().get(option)
        if segment is None:
            store.pop(self._did, None)
        else:
            store[self._did] = segment
