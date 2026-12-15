"""Einrichtung über die Oberfläche."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .api import (
    DiginamicAuthError,
    DiginamicClient,
    DiginamicConnectionError,
    DiginamicError,
    DiginamicNotFoundError,
)
from .const import (
    CONF_METER_NUMBER,
    CONF_SCAN_INTERVAL_HOURS,
    CONF_TENANT,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DEFAULT_TENANT,
    DOMAIN,
)


class DiginamicConfigFlow(ConfigFlow, domain=DOMAIN):
    """Zählernummer und Gemeinde abfragen und gegen das Portal prüfen."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> OptionsFlow:
        return DiginamicOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            meter_number = user_input[CONF_METER_NUMBER].strip()
            tenant = user_input[CONF_TENANT].strip().lower()

            await self.async_set_unique_id(f"{tenant}_{meter_number}".lower())
            self._abort_if_unique_id_configured()

            client = DiginamicClient(
                async_get_clientsession(self.hass), tenant, meter_number
            )
            try:
                await client.get_meter()
            except DiginamicAuthError:
                errors["base"] = "invalid_meter"
            except DiginamicNotFoundError:
                errors["base"] = "invalid_tenant"
            except DiginamicConnectionError:
                errors["base"] = "cannot_connect"
            except DiginamicError:
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(
                    title=f"Wasserzähler …{meter_number[-4:]}",
                    data={CONF_METER_NUMBER: meter_number, CONF_TENANT: tenant},
                )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_METER_NUMBER,
                    default=(user_input or {}).get(CONF_METER_NUMBER, ""),
                ): str,
                vol.Required(
                    CONF_TENANT,
                    default=(user_input or {}).get(CONF_TENANT, DEFAULT_TENANT),
                ): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)


class DiginamicOptionsFlow(OptionsFlow):
    """Abfrageintervall einstellen."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={
                    CONF_SCAN_INTERVAL_HOURS: int(user_input[CONF_SCAN_INTERVAL_HOURS])
                }
            )

        current = self.config_entry.options.get(
            CONF_SCAN_INTERVAL_HOURS, DEFAULT_SCAN_INTERVAL_HOURS
        )
        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL_HOURS, default=current): NumberSelector(
                    NumberSelectorConfig(
                        min=1,
                        max=24,
                        step=1,
                        unit_of_measurement="h",
                        mode=NumberSelectorMode.BOX,
                    )
                )
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
