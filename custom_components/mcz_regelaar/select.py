from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError
from .settings import CHOICES, DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(Choice(hass.data[DOMAIN], key) for key in CHOICES)


class Choice(SelectEntity):
    _attr_should_poll = False

    def __init__(self, bridge, key):
        self.bridge, self.key = bridge, key
        self._attr_name = "MCZ " + key
        self._attr_unique_id = "mcz_regelaar_" + key
        self._attr_options = CHOICES[key]

    @property
    def current_option(self):
        return self.bridge.values[self.key]

    async def async_select_option(self, option):
        if self.bridge.enabled or option not in self._attr_options:
            raise HomeAssistantError("Zet de regeling uit en controleer de keuze.")
        self.bridge.values[self.key] = option
        self.async_write_ha_state()
