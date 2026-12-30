"""Leesbare weergave van FC04 R1019 zonder invloed op de regelkring."""
import json

from homeassistant.components import mqtt
from homeassistant.components.sensor import SensorEntity
from homeassistant.core import callback

from .diagnostics import Diagnostic, SENSORS
from .settings import DEVICE, DOMAIN

RAW = {
    "status": "werkingsstatus",
    "status_code": "statuscode_r1094",
    "code": "werkingscode_r1000",
    "request": "aanvraag",
    "flame": "gevraagde_vlam",
    "power": "vermogensniveau",
    "special": "speciale_cyclus_b1004",
    "temp_1009": "sensor_r1009_indicatief",
    "temp_1014": "rookgas_r1014_indicatief",
    "r1015": "r1015_ruw",
    "r1017": "afzuiging_gevraagd_r1017_ruw",
    "r1018": "afzuiging_gemeten_r1018_ruw",
    "r1019": "r1019_ruw",
    "fan1_set": "ventilator_1_instelling",
    "fan1_raw": "ventilator_1_actueel_ruw",
    "fan2_set": "ventilator_2_instelling",
    "fan2_raw": "ventilator_2_actueel_ruw",
    "fan3_set": "ventilator_3_instelling",
    "fan3_raw": "ventilator_3_actueel_ruw"
}

LABELS = {
    0: "Stilstand",
    311: "Pellettoevoer stand 1",
    544: "Pellettoevoer stand 2",
    650: "Pellettoevoer speciale cyclus",
    910: "Pellettoevoer stand 3",
    1155: "Pellettoevoer stand 4",
    1400: "Pellettoevoer stand 5",
}
EXPIRE_SECONDS = 45  # Gelijk aan de MQTT Discovery-sensor voor de ruwe waarde.


async def async_setup_entry(hass, entry, async_add_entities):
    bridge = hass.data[DOMAIN]
    entities = [PelletFeed(bridge), *(Reading(bridge, key) for key in SENSORS)]
    if entry.data.get("native"):
        entities.extend(Telemetry(bridge, key) for key in RAW)
        bridge.cleanup.append(await mqtt.async_subscribe(
            hass, bridge.base + "/state", bridge.telemetry))
    async_add_entities(entities)


class Reading(Diagnostic, SensorEntity):
    @property
    def native_value(self):
        return self.reading[0]

    @property
    def native_unit_of_measurement(self):
        return self.reading[1].get("unit_of_measurement")


class PelletFeed(SensorEntity):
    _attr_device_info = DEVICE
    _attr_translation_key = "pellettoevoer"
    _attr_has_entity_name = True
    _attr_unique_id = "mcz_regelaar_pellettoevoer"
    _attr_should_poll = False
    _attr_icon = "mdi:grain"

    def __init__(self, bridge):
        self.bridge = bridge
        self.entity_id = "sensor.mcz_pellettoevoer"
        self.raw = None
        self._expiry = None

    @property
    def available(self):
        return self.raw is not None and self.bridge.online and not self.bridge.closed

    @property
    def native_value(self):
        if self.raw is None:
            return None
        return LABELS.get(self.raw, f"Onbekende stand ({self.raw})")

    @property
    def extra_state_attributes(self):
        return {"r1019": self.raw}

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.bridge.feed = self
        self.async_on_remove(self._detach)
        self.async_on_remove(await mqtt.async_subscribe(
            self.hass, self.bridge.base + "/state", self.receive))

    @callback
    def _detach(self):
        if self.bridge.feed is self:
            self.bridge.feed = None
        if self._expiry is not None:
            self._expiry.cancel()
            self._expiry = None

    @callback
    def clear(self):
        if self._expiry is not None:
            self._expiry.cancel()
            self._expiry = None
        if self.raw is not None:
            self.raw = None
            self.async_write_ha_state()

    @callback
    def receive(self, msg):
        if (self.bridge.feed is not self or self.bridge.closed
                or not self.bridge.online or msg.retain):
            return
        try:
            data = json.loads(msg.payload)
        except (ValueError, RecursionError):
            data = None
        raw = data.get("r1019") if isinstance(data, dict) else None
        if type(raw) is not int or not 0 <= raw <= 65535:
            self.clear()
            return
        if self._expiry is not None:
            self._expiry.cancel()
        self._expiry = self.hass.loop.call_later(EXPIRE_SECONDS, self.clear)
        if self.raw != raw:
            self.raw = raw
            self.async_write_ha_state()


class Telemetry(Reading):
    def __init__(self, bridge, key):
        super().__init__(bridge, "musa_2_0_" + RAW[key])
        self._attr_translation_key = "raw_" + key
