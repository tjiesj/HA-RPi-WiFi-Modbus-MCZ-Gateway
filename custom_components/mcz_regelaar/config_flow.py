"""Eén regelaar per Home Assistant-installatie."""
import voluptuous as vol
import time
from homeassistant import config_entries
from homeassistant.helpers import selector

from .settings import DEFAULT_BASE, DOMAIN, validate_base, valid_source


def source_selector():
    return selector.EntitySelector(
        selector.EntitySelectorConfig(domain=["climate", "sensor"]))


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
            if not valid_source(self.hass.states.get(thermostat), thermostat):
                errors["thermostat"] = "invalid_thermostat"
            if not errors:
                await self.async_set_unique_id(DOMAIN)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="MCZ MUSA", data=user_input)
        schema = vol.Schema({
            vol.Required("thermostat"): source_selector(),
            vol.Required("base", default=DEFAULT_BASE): str,
            vol.Optional("native", default=False): bool,
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        bridge = self.hass.data.get(DOMAIN)
        if bridge and (bridge.enabled or bridge.logic.pending or bridge.lock.locked()):
            return self.async_abort(reason="busy")
        errors = {}
        if user_input is not None:
            source = user_input["thermostat"]
            if user_input.get("native") and not entry.data.get("native"):
                report = bridge.report if bridge and bridge.online else {}
                if (report.get("sensors") != "native" or
                        not -2 <= time.time() - report.get("stamp", 0) <= 12):
                    return self.async_abort(reason="native_not_ready")
            if valid_source(self.hass.states.get(source), source):
                return self.async_update_reload_and_abort(
                    entry, data_updates=user_input)
            errors["thermostat"] = "invalid_thermostat"
        return self.async_show_form(
            step_id="reconfigure", errors=errors,
            data_schema=vol.Schema({
                vol.Required("thermostat", default=entry.data["thermostat"]): source_selector(),
                vol.Optional("native", default=entry.data.get("native",False)): bool,
            }))
