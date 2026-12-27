"""Constants for the Xiaomi Home websocket integration."""

from __future__ import annotations

DOMAIN = "xiaomi"

# Connection
CONF_WS_URL = "ws_url"
# The hostname of the add-on if it is installed from github.com/alex-savin/hassio-apps
DEFAULT_WS_URL = "ws://a06ed963-xiaomi-ws:8080/ws"
RECONNECT_DELAY = 10
# Failed status polls in a row until a vacuum counts as unavailable. Until then,
# its entities keep their last state.
MAX_STATUS_FAILURES = 3

# The add-on answers a login that Xiaomi rejected with this HTTP status
HTTP_LOGIN_REJECTED = 422

# Dispatcher signals
UPDATE_SIGNAL = "xiaomi_update"
MAP_SIGNAL = "xiaomi_map"

# Credential fields (POSTed to the add-on's /auth/config)
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_REGION = "region"
CONF_DEVICE_ID = "device_id"

# Only needed if api_token is set in the add-on's options
CONF_API_TOKEN = "api_token"

DEFAULT_REGION = "cn"
REGIONS = ["cn", "de", "us", "ru", "sg", "tw", "i2"]

# Human-readable fan speed labels mapped to miio/Roborock custom-mode levels.
# These labels are what the Fan Speed select and the vacuum's fan-speed list
# show in the UI. Values vary by model; these cover the common Roborock set and
# degrade gracefully (an unknown numeric speed is surfaced as its raw string).
# "Gentle" is the speed for mopping; newer models with a mop turn the fan off.
FAN_SPEED_TO_LEVEL = {
    "Quiet": 101,
    "Balanced": 102,
    "Turbo": 103,
    "Max": 104,
    "Gentle": 105,
    "Max Plus": 108,
}
LEVEL_TO_FAN_SPEED = {level: name for name, level in FAN_SPEED_TO_LEVEL.items()}

# Only some newer models have Max Plus, so it is offered only while in use.
_OPTIONAL_FAN_SPEEDS = {"Max Plus"}


def fan_speed_options(level: int | None) -> list[str]:
    """Return the fan speeds to offer to a vacuum that runs at ``level``."""
    current = LEVEL_TO_FAN_SPEED.get(level) if level is not None else None
    return [
        name
        for name in FAN_SPEED_TO_LEVEL
        if name not in _OPTIONAL_FAN_SPEEDS or name == current
    ]
