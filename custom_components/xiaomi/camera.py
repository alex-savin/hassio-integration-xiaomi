"""Camera entity exposing the live Xiaomi vacuum map."""

from __future__ import annotations

from typing import Any, Dict

from homeassistant.components.camera import Camera
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MAP_SIGNAL, UPDATE_SIGNAL
from .entity import XiaomiEntity
from .helpers import async_api_image


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    added: set[str] = set()

    @callback
    def _maybe_add_entities() -> None:
        new_entities: list[XiaomiVacuumCamera] = []
        store: Dict[str, Any] = hass.data.get(DOMAIN, {})
        for did, device in store.get("devices", {}).items():
            key = f"{did}-map"
            if key in added:
                continue
            added.add(key)
            new_entities.append(XiaomiVacuumCamera(did, device))
        if new_entities:
            async_add_entities(new_entities)

    _maybe_add_entities()
    entry.async_on_unload(
        async_dispatcher_connect(hass, UPDATE_SIGNAL, _maybe_add_entities)
    )


class XiaomiVacuumCamera(XiaomiEntity, Camera):
    _attr_name = "Map"
    _attr_icon = "mdi:map"

    def __init__(self, did: str, device: Dict[str, Any]) -> None:
        XiaomiEntity.__init__(self, did, device)
        Camera.__init__(self)
        self._attr_unique_id = f"{did}-map"
        self.content_type = "image/png"
        self._image: bytes | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # A new map render arrived — nudge HA to re-pull the image.
        self.async_on_remove(
            async_dispatcher_connect(self.hass, MAP_SIGNAL, self._handle_map)
        )

    @callback
    def _handle_map(self, did: str) -> None:
        if did == self._did:
            self.async_write_ha_state()

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        info = self.hass.data.get(DOMAIN, {}).get("maps", {}).get(self._did, {})
        return {
            "map_seq": info.get("seq"),
            "robot": info.get("robot"),
            "map_time": info.get("time"),
        }

    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        try:
            url = f"{self._base_http}/device/{self._did}/map.png"
            self._image = await async_api_image(self.hass, url)
        except HomeAssistantError:
            # Keep the last good frame (e.g. while the robot is docked and the
            # add-on has no fresher render).
            pass
        return self._image
