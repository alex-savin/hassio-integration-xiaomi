"""Config flow for the Xiaomi Home websocket integration with 2FA assist."""

from __future__ import annotations

import secrets
from collections.abc import Mapping
from typing import Any, Dict

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_API_TOKEN,
    CONF_DEVICE_ID,
    CONF_PASSWORD,
    CONF_REGION,
    CONF_USERNAME,
    CONF_WS_URL,
    DEFAULT_REGION,
    DEFAULT_WS_URL,
    DOMAIN,
    HTTP_LOGIN_REJECTED,
    REGIONS,
)
from .helpers import (
    HTTP_TIMEOUT,
    LOGIN_TIMEOUT,
    XiaomiApiError,
    async_api_json,
    http_base,
    normalize_ws_url,
)

TITLE = "Xiaomi Home Websocket"

_SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _error_key(err: XiaomiApiError) -> str:
    if err.status == 401:
        return "invalid_api_token"
    if err.status == HTTP_LOGIN_REJECTED:
        return "invalid_auth"
    return "cannot_connect"


class XiaomiConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._data: Dict[str, Any] = {}

    async def _call(
        self,
        method: str,
        path: str,
        timeout: float = LOGIN_TIMEOUT,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        return await async_api_json(
            self.hass,
            method,
            f"{http_base(self._data[CONF_WS_URL])}{path}",
            api_token=self._data.get(CONF_API_TOKEN),
            timeout=timeout,
            **kwargs,
        )

    async def _async_log_in(self, errors: Dict[str, str]) -> ConfigFlowResult | None:
        """Log in with the entered data. Returns None if that adds an error."""
        creds = (CONF_USERNAME, CONF_PASSWORD, CONF_REGION, CONF_DEVICE_ID)
        try:
            answer = await self._call(
                "post",
                "/auth/config",
                payload={key: self._data.get(key) for key in creds},
            )
            if answer.get("requires_2fa"):
                await self._call("post", "/auth/send_code")
        except XiaomiApiError as err:
            errors["base"] = _error_key(err)
            return None
        if answer.get("requires_2fa"):
            return await self.async_step_verify()
        return self._finish()

    def _finish(self) -> ConfigFlowResult:
        if self.source == config_entries.SOURCE_REAUTH:
            return self.async_update_reload_and_abort(
                self._get_reauth_entry(), data=self._data
            )
        return self.async_create_entry(title=TITLE, data=self._data)

    async def async_step_user(
        self, user_input: Dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        errors: Dict[str, str] = {}
        if user_input is not None:
            try:
                ws_url = normalize_ws_url(user_input[CONF_WS_URL])
            except ValueError:
                errors[CONF_WS_URL] = "invalid_url"
            else:
                self._data = {**user_input, CONF_WS_URL: ws_url}
                if result := await self._async_log_in(errors):
                    return result

        data_schema = vol.Schema(
            {
                vol.Required(CONF_WS_URL, default=DEFAULT_WS_URL): str,
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): _SECRET,
                vol.Optional(CONF_REGION, default=DEFAULT_REGION): vol.In(REGIONS),
                vol.Required(CONF_DEVICE_ID, default=secrets.token_hex(16)): str,
                vol.Optional(CONF_API_TOKEN): _SECRET,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(data_schema, user_input),
            errors=errors,
        )

    async def async_step_verify(
        self, user_input: Dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: Dict[str, str] = {}
        if user_input is not None:
            try:
                await self._call(
                    "post", "/auth/verify", params={"code": user_input["code"]}
                )
            except XiaomiApiError as err:
                errors["base"] = (
                    "invalid_code" if err.status == 400 else _error_key(err)
                )
            else:
                return self._finish()

        return self.async_show_form(
            step_id="verify",
            data_schema=vol.Schema({vol.Required("code"): str}),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Xiaomi rejected the stored login, or asks for a verification."""
        self._data = dict(entry_data)
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: Dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: Dict[str, str] = {}
        if user_input is not None:
            self._data[CONF_PASSWORD] = user_input[CONF_PASSWORD]
            if result := await self._async_log_in(errors):
                return result
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): _SECRET}),
            description_placeholders={"username": self._data[CONF_USERNAME]},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: Dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change how to connect to the add-on; the credentials stay the same."""
        entry = self._get_reconfigure_entry()
        errors: Dict[str, str] = {}
        if user_input is not None:
            try:
                ws_url = normalize_ws_url(user_input[CONF_WS_URL])
            except ValueError:
                errors[CONF_WS_URL] = "invalid_url"
            else:
                self._data = {
                    k: v for k, v in entry.data.items() if k != CONF_API_TOKEN
                }
                self._data |= {**user_input, CONF_WS_URL: ws_url}
                try:
                    await self._call("get", "/auth/status", timeout=HTTP_TIMEOUT)
                except XiaomiApiError as err:
                    errors["base"] = _error_key(err)
                else:
                    return self.async_update_reload_and_abort(entry, data=self._data)

        data_schema = vol.Schema(
            {
                vol.Required(CONF_WS_URL): str,
                vol.Optional(CONF_API_TOKEN): _SECRET,
            }
        )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                data_schema, user_input or entry.data
            ),
            errors=errors,
        )
