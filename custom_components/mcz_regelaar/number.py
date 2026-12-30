from homeassistant.components.number import NumberEntity
from .settings import DEVICE, DOMAIN, NUMBERS


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(Setting(hass.data[DOMAIN], key) for key in NUMBERS)


class Setting(NumberEntity):
    _attr_device_info = DEVICE
    _attr_should_poll = False

    def __init__(self, bridge, key):
        self.bridge, self.key = bridge, key
        if key == "doel":
            bridge.goal_entity = self
        name, low, high, step, _, unit = NUMBERS[key]
        self._attr_name = "MCZ " + name
        self._attr_unique_id = "mcz_regelaar_" + key
        self._attr_native_min_value = low
        self._attr_native_max_value = high
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = unit

    @property
    def native_value(self):
        return self.bridge.values[self.key]

    async def async_set_native_value(self, value):
        self.bridge.set_value(self.key, value)
        self.async_write_ha_state()
