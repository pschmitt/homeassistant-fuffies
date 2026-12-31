"""Setup of Fuffies in the user interface."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_SCAN_INTERVAL, CONF_TOKEN, CONF_URL, CONF_VERIFY_SSL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    FuffiesAuthError,
    FuffiesClient,
    FuffiesError,
    InsecureAddressError,
    clean_address,
)
from .const import DEFAULT_MINUTES, DOMAIN
from .coordinator import FuffiesConfigEntry

ADDRESS = TextSelector(TextSelectorConfig(type=TextSelectorType.URL, autocomplete="url"))
TOKEN = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off"))

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_URL): ADDRESS,
        vol.Required(CONF_TOKEN): TOKEN,
        vol.Required(CONF_VERIFY_SSL, default=True): BooleanSelector(),
    }
)
RECONFIGURE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_URL): ADDRESS,
        vol.Optional(CONF_TOKEN): TOKEN,
        vol.Required(CONF_VERIFY_SSL, default=True): BooleanSelector(),
    }
)
REAUTH_SCHEMA = vol.Schema({vol.Required(CONF_TOKEN): TOKEN})


class FuffiesConfigFlow(ConfigFlow, domain=DOMAIN):
    """Asks for the address and a token."""

    VERSION = 1
    _server: str

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: FuffiesConfigEntry) -> OptionsFlow:
        """How often to ask."""
        return FuffiesOptionsFlow()

    async def _check(self, data: dict[str, Any]) -> dict[str, str]:
        """Clean the values and try them. Returns the errors for the form."""
        try:
            data[CONF_URL] = clean_address(data[CONF_URL])
        except InsecureAddressError:
            return {CONF_URL: "https_needed"}
        except ValueError:
            return {CONF_URL: "invalid_url"}
        data[CONF_TOKEN] = data[CONF_TOKEN].strip()
        session = async_get_clientsession(self.hass, verify_ssl=data[CONF_VERIFY_SSL])
        try:
            me = await FuffiesClient(session, data[CONF_URL], data[CONF_TOKEN]).me()
        except FuffiesAuthError:
            return {CONF_TOKEN: "invalid_auth"}
        except FuffiesError:
            return {"base": "cannot_connect"}
        # The id stays when the address changes. Servers before 0.1.0 have none.
        self._server = me.get("server") or data[CONF_URL]
        return {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Add a server."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = dict(user_input)
            errors = await self._check(data)
            if not errors:
                await self.async_set_unique_id(self._server)
                self._abort_if_unique_id_configured()
                self._async_abort_entries_match({CONF_URL: data[CONF_URL]})
                return self.async_create_entry(title="Fuffies", data=data)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the address. An empty token keeps the old one."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**user_input, CONF_TOKEN: user_input.get(CONF_TOKEN) or entry.data[CONF_TOKEN]}
            errors = await self._check(data)
            if not errors:
                await self.async_set_unique_id(self._server)
                if any(
                    other.unique_id == self.unique_id and other.entry_id != entry.entry_id
                    for other in self._async_current_entries()
                ):
                    return self.async_abort(reason="already_configured")
                return self.async_update_reload_and_abort(entry, unique_id=self._server, data=data)
        shown = user_input or {k: entry.data[k] for k in (CONF_URL, CONF_VERIFY_SSL)}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(RECONFIGURE_SCHEMA, shown),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The token is refused."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for another token."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, **user_input}
            errors = await self._check(data)
            if not errors:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_TOKEN: data[CONF_TOKEN]})
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=REAUTH_SCHEMA,
            errors=errors,
            description_placeholders={"url": entry.data[CONF_URL]},
        )


class FuffiesOptionsFlow(OptionsFlowWithReload):
    """How often to ask."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the interval."""
        if user_input is not None:
            return self.async_create_entry(data={CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL])})
        minutes = self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_MINUTES)
        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL, default=minutes): NumberSelector(
                    NumberSelectorConfig(
                        min=1,
                        max=1440,
                        step=1,
                        mode=NumberSelectorMode.BOX,
                        unit_of_measurement="min",
                    )
                )
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
