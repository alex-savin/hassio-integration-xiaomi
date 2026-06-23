"""Sensor entities for Xiaomi Home robot vacuums."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfArea, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, UPDATE_SIGNAL
from .entity import XiaomiEntity
from .helpers import status_object


def _clean_area(device: Dict[str, Any]) -> float | None:
    raw = status_object(device).get("clean_area")
    if raw is None:
        return None
    # Roborock reports the cleaned area in mm².
    return round(float(raw) / 1_000_000, 2)


def _clean_time(device: Dict[str, Any]) -> int | None:
    raw = status_object(device).get("clean_time")
    if raw is None:
        return None
    return round(float(raw) / 60)


@dataclass(frozen=True, kw_only=True)
class XiaomiSensorDescription(SensorEntityDescription):
    value_fn: Callable[[Dict[str, Any]], Any]


SENSOR_DESCRIPTIONS: List[XiaomiSensorDescription] = [
    XiaomiSensorDescription(
        key="battery",
        name="Battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.get("battery"),
    ),
    XiaomiSensorDescription(
        key="status",
        name="Status",
        icon="mdi:robot-vacuum",
        value_fn=lambda d: d.get("state"),
    ),
    XiaomiSensorDescription(
        key="fan_speed",
        name="Fan Speed",
        icon="mdi:fan",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.get("fan_speed"),
    ),
    XiaomiSensorDescription(
        key="cleaning_area",
        name="Cleaning Area",
        native_unit_of_measurement=UnitOfArea.SQUARE_METERS,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:ruler-square",
        value_fn=_clean_area,
    ),
    XiaomiSensorDescription(
        key="cleaning_time",
        name="Cleaning Time",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        icon="mdi:timer-outline",
        value_fn=_clean_time,
    ),
]


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    added: set[str] = set()

    @callback
    def _maybe_add_entities() -> None:
        new_entities: list[XiaomiSensor] = []
        store: Dict[str, Any] = hass.data.get(DOMAIN, {})
        for did, device in store.get("devices", {}).items():
            for desc in SENSOR_DESCRIPTIONS:
                key = f"{did}-{desc.key}"
                if key in added:
                    continue
                added.add(key)
                new_entities.append(XiaomiSensor(did, device, desc))
        if new_entities:
            async_add_entities(new_entities)

    _maybe_add_entities()
    entry.async_on_unload(
        async_dispatcher_connect(hass, UPDATE_SIGNAL, _maybe_add_entities)
    )


class XiaomiSensor(XiaomiEntity, SensorEntity):
    entity_description: XiaomiSensorDescription

    def __init__(
        self, did: str, device: Dict[str, Any], description: XiaomiSensorDescription
    ) -> None:
        super().__init__(did, device)
        self.entity_description = description
        self._attr_unique_id = f"{did}-{description.key}"

    @property
    def native_value(self) -> Any:
        device = self._device
        if not device:
            return None
        return self.entity_description.value_fn(device)
