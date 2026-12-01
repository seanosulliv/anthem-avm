"""Set up from the UI."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers.device_registry import format_mac

from .const import CONF_ZONE_2, DOMAIN
from .protocol import DEFAULT_PORT, AvmClient, AvmError


class AvmConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> AvmOptionsFlow:
        return AvmOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._async_connect_step("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._async_connect_step("reconfigure", user_input)

    async def _async_connect_step(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            client = AvmClient(user_input[CONF_HOST], user_input[CONF_PORT])
            try:
                await client.start()
            except AvmError:
                errors["base"] = "cannot_connect"
            else:
                state = dict(client.state)
                await client.stop()
                if not (mac := state.get("EMAC")):
                    errors["base"] = "unsupported"
                else:
                    await self.async_set_unique_id(format_mac(mac))
                    if self.source == SOURCE_RECONFIGURE:
                        self._abort_if_unique_id_mismatch()
                        return self.async_update_reload_and_abort(
                            self._get_reconfigure_entry(), data_updates=user_input
                        )
                    self._abort_if_unique_id_configured(updates=user_input)
                    return self.async_create_entry(
                        title=state.get("GCDN") or f"Anthem {state.get('IDM', 'AVM')}",
                        data=user_input,
                    )

        defaults = user_input or (
            self._get_reconfigure_entry().data
            if self.source == SOURCE_RECONFIGURE
            else {}
        )
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, vol.UNDEFINED)): str,
                vol.Required(
                    CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
            }
        )
        return self.async_show_form(step_id=step_id, data_schema=schema, errors=errors)


class AvmOptionsFlow(OptionsFlowWithReload):
    """Options. The entry reloads when they are saved."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_ZONE_2, True)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({vol.Required(CONF_ZONE_2, default=current): bool}),
        )
