"""Entiteiten met stabiele sleutels voor bestaande dashboards."""
from .settings import DOMAIN, DEVICE

SENSORS = "gateway kamer berekend_advies berekende_stap regelstatus wachttijd laatste_bijsturing laatste_blokkering laatste_blokkering_tijd temperatuurverschil meetleeftijd sim_proportioneel sim_incrementeel proef_resterend modbus fouten bevestiging gatewayreden busfout start_resterend gatewayversie sensorroute laatste_communicatie".split()
BINARY = "stop_vrij start_vrij korf_bevestigen mqtt_verbinding modbus_verbinding".split()


def migrate_ids(hass, entry, registry):
    """Plan eerst alle hernoemingen. Wijzig nooit een andere registratie."""
    import re
    from homeassistant.exceptions import ConfigEntryError
    targets = {"sensor": ["kamer", "gateway", "busfout"], "binary_sensor": ["stop_vrij"]}
    if entry.data.get("native"):
        from .sensor import RAW
        targets["sensor"].extend("musa_2_0_" + name for name in RAW.values())
    moves, blocked = [], []
    for domain, keys in targets.items():
        for key in keys:
            target = f"{domain}.mcz_{key}"
            current = registry.async_get_entity_id(domain, DOMAIN, f"{DOMAIN}_diag_{key}")
            if current:
                row = registry.async_get(current)
                if row.config_entry_id != entry.entry_id:
                    blocked.append(target)
                    continue
                if current == target or not re.fullmatch(re.escape(target) + r"_[0-9]+", current):
                    continue  # Respecteer een bewuste eigen naam.
            if registry.async_get(target) or hass.states.get(target) is not None:
                blocked.append(target)
            elif current:
                moves.append((current, target))
    if blocked:
        raise ConfigEntryError("MCZ: maak oude entiteitsnamen vrij en herlaad de integratie. "
                               "Controleer eerst de eigenaar en MQTT Discovery. " + ", ".join(blocked))
    for current, target in moves:
        registry.async_update_entity(current, new_entity_id=target)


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
