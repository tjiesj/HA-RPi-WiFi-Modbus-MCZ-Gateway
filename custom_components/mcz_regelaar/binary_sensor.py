from homeassistant.components.binary_sensor import BinarySensorEntity

from .diagnostics import BINARY, Diagnostic
from .settings import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(Flag(hass.data[DOMAIN], key) for key in BINARY)


class Flag(Diagnostic, BinarySensorEntity):
    @property
    def is_on(self):
        value = self.reading[0]
        return None if value is None else value == "on"
