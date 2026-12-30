"""Vrijgave in HA begint bij elke start uit."""
from homeassistant.components.switch import SwitchEntity
from .settings import DEVICE, DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    bridge = hass.data[DOMAIN]
    bridge.switch = Regulation(bridge)
    async_add_entities([bridge.switch])


class Regulation(SwitchEntity):
    _attr_device_info = DEVICE
    _attr_name = "MCZ regeling"
    _attr_unique_id = "mcz_regelaar_regeling"
    _attr_should_poll = False

    def __init__(self, bridge):
        self.bridge = bridge

    @property
    def is_on(self):
        return self.bridge.enabled

    async def async_turn_on(self, **kwargs):
        self.bridge.enabled = True
        self.bridge.refresh_climate()
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        self.bridge.enabled = False
        self.bridge.refresh_climate()
        self.async_write_ha_state()
