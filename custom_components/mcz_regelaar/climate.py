"""Virtuele thermostaat. Alleen de bestaande schakelaar geeft regeling vrij."""
import time

from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACMode
from homeassistant.const import UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError

from .settings import DEVICE, DOMAIN, NUMBERS


async def async_setup_entry(hass, entry, async_add_entities):
    bridge = hass.data[DOMAIN]
    bridge.climate = Thermostat(bridge)
    async_add_entities([bridge.climate])


class Thermostat(ClimateEntity):
    _attr_device_info = DEVICE
    _attr_name = "MCZ thermostaat"
    _attr_unique_id = "mcz_regelaar_thermostaat"
    _attr_should_poll = False
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_precision = 0.1
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE
    _attr_min_temp, _attr_max_temp, _attr_target_temperature_step = NUMBERS["doel"][1:4]
    _enable_turn_on_off_backwards_compatibility = False

    def __init__(self, bridge):
        self.bridge = bridge

    @property
    def extra_state_attributes(self):
        return {"mcz_virtual": True, "temperature_source": self.bridge.thermostat}

    @property
    def hvac_mode(self):
        return HVACMode.HEAT if self.bridge.enabled else HVACMode.OFF

    @property
    def hvac_modes(self):
        # Geen tweede bediening voor de vrijgave.
        return [self.hvac_mode]

    async def async_set_hvac_mode(self, hvac_mode):
        if hvac_mode != self.hvac_mode:
            raise HomeAssistantError("Gebruik de MCZ-regelschakelaar.")

    @property
    def current_temperature(self):
        values = self.bridge.inputs(time.time())
        if 0 <= values["age"] < values["timeout"]:
            return values["room"]
        return None

    @property
    def target_temperature(self):
        return self.bridge.values["doel"]

    async def async_set_temperature(self, **kwargs):
        if "hvac_mode" in kwargs:
            await self.async_set_hvac_mode(kwargs["hvac_mode"])
        self.bridge.set_value("doel", kwargs.get("temperature"))
