"""Binary sensor entities for Xiaomi Home robot vacuums."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, UPDATE_SIGNAL
from .entity import XiaomiEntity
from .helpers import status_object


def _has_error(device: Dict[str, Any]) -> bool:
    if device.get("state") == "error":
        return True
    code = status_object(device).get("error_code")
    return bool(code)


@dataclass(frozen=True, kw_only=True)
class XiaomiBinarySensorDescription(BinarySensorEntityDescription):
    value_fn: Callable[[Dict[str, Any]], bool | None]
    needs_status: bool = True


BINARY_SENSOR_DESCRIPTIONS: List[XiaomiBinarySensorDescription] = [
    XiaomiBinarySensorDescription(
        key="cleaning",
        name="Cleaning",
        device_class=BinarySensorDeviceClass.RUNNING,
        value_fn=lambda d: d.get("cleaning"),
    ),
    XiaomiBinarySensorDescription(
        key="problem",
        name="Problem",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_has_error,
    ),
    XiaomiBinarySensorDescription(
        key="online",
        name="Online",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: bool(d.get("online")),
        needs_status=False,
    ),
]


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    added: set[str] = set()

    @callback
    def _maybe_add_entities() -> None:
        new_entities: list[XiaomiBinarySensor] = []
        store: Dict[str, Any] = hass.data.get(DOMAIN, {})
        for did, device in store.get("devices", {}).items():
            for desc in BINARY_SENSOR_DESCRIPTIONS:
                key = f"{did}-{desc.key}"
                if key in added:
                    continue
                added.add(key)
                new_entities.append(XiaomiBinarySensor(did, device, desc))
        if new_entities:
            async_add_entities(new_entities)

    _maybe_add_entities()
    entry.async_on_unload(
        async_dispatcher_connect(hass, UPDATE_SIGNAL, _maybe_add_entities)
    )


class XiaomiBinarySensor(XiaomiEntity, BinarySensorEntity):
    entity_description: XiaomiBinarySensorDescription

    def __init__(
        self,
        did: str,
        device: Dict[str, Any],
        description: XiaomiBinarySensorDescription,
    ) -> None:
        super().__init__(did, device)
        self.entity_description = description
        self._attr_unique_id = f"{did}-{description.key}"
        self._needs_status = description.needs_status

    @property
    def is_on(self) -> bool | None:
        device = self._device
        if not device:
            return None
        return self.entity_description.value_fn(device)
