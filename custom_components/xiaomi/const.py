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
