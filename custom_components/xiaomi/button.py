"""Button entities for Xiaomi Home vacuum actions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, UPDATE_SIGNAL
from .entity import XiaomiEntity


@dataclass(frozen=True, kw_only=True)
class XiaomiButtonDescription:
    key: str
    name: str
    icon: str
    action: str


BUTTON_DESCRIPTIONS: List[XiaomiButtonDescription] = [
    XiaomiButtonDescription(key="start", name="Start", icon="mdi:play", action="start"),
    XiaomiButtonDescription(key="stop", name="Stop", icon="mdi:stop", action="stop"),
    XiaomiButtonDescription(
        key="pause", name="Pause", icon="mdi:pause", action="pause"
    ),
    XiaomiButtonDescription(
        key="dock", name="Return to Dock", icon="mdi:home-import-outline", action="dock"
    ),
    XiaomiButtonDescription(
        key="locate", name="Locate", icon="mdi:map-marker", action="locate"
    ),
    XiaomiButtonDescription(
        key="refresh_map",
        name="Refresh Map",
        icon="mdi:map-search",
        action="refresh_map",
    ),
    XiaomiButtonDescription(
        key="poll", name="Refresh", icon="mdi:refresh", action="poll"
    ),
]


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    added: set[str] = set()

    @callback
    def _maybe_add_entities() -> None:
        new_entities: list[XiaomiButton] = []
        store: Dict[str, Any] = hass.data.get(DOMAIN, {})
        for did, device in store.get("devices", {}).items():
            for desc in BUTTON_DESCRIPTIONS:
                key = f"{did}-{desc.key}"
                if key in added:
                    continue
                added.add(key)
                new_entities.append(XiaomiButton(did, device, desc))
        if new_entities:
            async_add_entities(new_entities)

    _maybe_add_entities()
    entry.async_on_unload(
        async_dispatcher_connect(hass, UPDATE_SIGNAL, _maybe_add_entities)
    )


class XiaomiButton(XiaomiEntity, ButtonEntity):
    def __init__(
        self,
        did: str,
        device: Dict[str, Any],
        description: XiaomiButtonDescription,
    ) -> None:
        super().__init__(did, device)
        self._description = description
        self._attr_unique_id = f"{did}-{description.key}"
        self._attr_name = description.name
        self._attr_icon = description.icon

    async def async_press(self) -> None:
        await self._command(self._description.action)
