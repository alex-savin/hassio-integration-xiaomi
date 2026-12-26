"""Helpers for building consistent device info for Xiaomi vacuums."""

from __future__ import annotations

from typing import Any, Dict

from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN


def device_base_name(did: str, device: Dict[str, Any]) -> str:
    """Best-effort friendly name for a vacuum."""
    return device.get("name") or device.get("model") or did


def _manufacturer(model: str | None) -> str:
    """Derive a manufacturer label from the MIoT model string.

    Models look like ``roborock.vacuum.s5`` or ``dreame.vacuum.p2008``; the
    leading token is the brand.
    """
    if not model:
        return "Xiaomi"
    brand = model.split(".", 1)[0]
    return {
        "roborock": "Roborock",
        "rockrobo": "Roborock",
        "dreame": "Dreame",
        "viomi": "Viomi",
        "mijia": "Xiaomi",
        "xiaomi": "Xiaomi",
        "ijai": "Xiaomi",
    }.get(brand, brand.capitalize() or "Xiaomi")


def build_device_info(did: str, device: Dict[str, Any], base_name: str) -> DeviceInfo:
    model = device.get("model")
    return DeviceInfo(
        identifiers={(DOMAIN, did)},
        manufacturer=_manufacturer(model),
        name=base_name,
        model=model,
    )
