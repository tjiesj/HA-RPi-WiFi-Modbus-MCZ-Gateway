"""Eén regelaar per Home Assistant-installatie."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector

from .settings import DEFAULT_BASE, DOMAIN, validate_base


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if DOMAIN in self.hass.data or self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        errors = {}
        if user_input is not None:
            try:
                validate_base(user_input["base"])
            except ValueError:
                errors["base"] = "invalid_base"
            thermostat = user_input["thermostat"]
            if not thermostat.startswith("climate.") or self.hass.states.get(thermostat) is None:
                errors["thermostat"] = "invalid_thermostat"
            if not errors:
                await self.async_set_unique_id(DOMAIN)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="MCZ MUSA", data=user_input)
        schema = vol.Schema({
            vol.Required("thermostat"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="climate")),
            vol.Required("base", default=DEFAULT_BASE): str,
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
