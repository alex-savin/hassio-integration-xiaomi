"""Constants for the Xiaomi Home websocket integration."""

from __future__ import annotations

DOMAIN = "xiaomi"

# Connection
CONF_WS_URL = "ws_url"
DEFAULT_WS_URL = "ws://xiaomi-ws:8080/ws"
RECONNECT_DELAY = 10

# Dispatcher signals
UPDATE_SIGNAL = "xiaomi_update"
MAP_SIGNAL = "xiaomi_map"

# Credential fields (POSTed to the add-on's /auth/config)
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_REGION = "region"
CONF_DEVICE_ID = "device_id"

DEFAULT_REGION = "cn"
REGIONS = ["cn", "de", "us", "ru", "sg", "tw", "i2"]

# Human-readable fan speed labels mapped to miio/Roborock custom-mode levels.
# These labels are what the Fan Speed select and the vacuum's fan-speed list
# show in the UI. Values vary by model; these cover the common Roborock set and
# degrade gracefully (an unknown numeric speed is surfaced as its raw string).
FAN_SPEED_TO_LEVEL = {
    "Quiet": 101,
    "Balanced": 102,
    "Turbo": 103,
    "Max": 104,
    "Max Plus": 105,
}
LEVEL_TO_FAN_SPEED = {level: name for name, level in FAN_SPEED_TO_LEVEL.items()}
