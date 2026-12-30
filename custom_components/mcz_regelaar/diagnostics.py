"""Entiteiten met stabiele sleutels voor bestaande dashboards."""
from .settings import DOMAIN, DEVICE

SENSORS = "gateway kamer berekend_advies berekende_stap regelstatus wachttijd laatste_bijsturing laatste_blokkering laatste_blokkering_tijd temperatuurverschil meetleeftijd sim_proportioneel sim_incrementeel proef_resterend modbus fouten bevestiging gatewayreden busfout start_resterend gatewayversie laatste_communicatie".split()
BINARY = "stop_vrij start_vrij korf_bevestigen mqtt_verbinding modbus_verbinding".split()


class Diagnostic:
    _attr_has_entity_name = True
    _attr_device_info = DEVICE
    _attr_should_poll = False

    def __init__(self, bridge, key):
        self.bridge = bridge
        domain = "binary_sensor" if key in BINARY else "sensor"
        self.key = key
        self.entity_id = self.source = f"{domain}.mcz_{key}"
        self._attr_unique_id = f"{DOMAIN}_diag_{key}"
        self._attr_translation_key = key
        bridge.listeners[self.source] = self

    @property
    def reading(self):
        return self.bridge.readings.get(self.source, (None, {}))

    @property
    def available(self):
        return self.reading[0] != "unavailable"

    @property
    def extra_state_attributes(self):
        return {k:v for k,v in self.reading[1].items()
                if k not in ("friendly_name","unit_of_measurement","ignition","simulation")}
