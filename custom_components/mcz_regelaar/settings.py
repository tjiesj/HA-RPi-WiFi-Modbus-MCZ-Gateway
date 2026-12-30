"""Gedeelde validatie voor de configuratie en het MQTT-contract."""
from collections.abc import Mapping
import re

DOMAIN = "mcz_regelaar"
DEVICE = {"identifiers": {(DOMAIN, "mcz_musa_20_comfort_air_01")}, "name": "MCZ MUSA 2.0", "manufacturer": "MCZ"}
DEFAULT_BASE = "mcz/musa01"
PROTOCOL = "1.2"
NUMBERS = {
    # sleutel: naam, minimum, maximum, stap, beginwaarde, eenheid
    "doel": ("Doeltemperatuur", 15, 25, 0.1, 22, "°C"),
    "offset": ("Temperatuurcorrectie", -5, 5, 0.1, 0, "°C"),
    "handmatig": ("Handmatige vlam", 1, 5, 1, 1, None),
    "minimum": ("Minimumvlam", 1, 5, 1, 1, None),
    "maximum": ("Maximumvlam", 1, 5, 1, 5, None),
    "stapgrootte": ("Temperatuur per stap", 0.1, 2, 0.1, 0.5, "°C"),
    "hysteresis": ("Hysterese", 0, 1, 0.1, 0, "°C"),
    "opregelen": ("Wachttijd omhoog", 60, 900, 5, 60, "s"),
    "afregelen": ("Wachttijd omlaag", 60, 900, 5, 60, "s"),
    "timeout": ("Time-out thermostaat", 60, 900, 5, 300, "s"),
}
CHOICES = {"modus": ["AUTO", "MAN"], "strategie": ["Proportioneel", "Incrementeel"]}


def validate_base(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*", value):
        raise ValueError("Ongeldig MQTT-basispad")
    return value


def valid_report(g):
    """Alleen een volledig, ondubbelzinnig rapport kan bediening vrijgeven."""
    return (isinstance(g, Mapping) and g.get("version") == PROTOCOL
            and type(g.get("stop_only", False)) is bool
            and (not g.get("stop_only") or (g.get("active") is False and g.get("allow_off") is True))
            and isinstance(g.get("fault"), str)
            and all(type(g.get(k)) is bool for k in ("active", "ready", "allow_off"))
            and all(isinstance(g.get(k), str) and g[k].strip() for k in ("session", "nonce"))
            and all(type(g.get(k)) is int and g[k] >= 0 for k in ("stamp", "cooldown", "last", "flame")))


def valid_setting(key, value):
    if key in CHOICES:
        return value in CHOICES[key]
    if key not in NUMBERS or type(value) not in (int, float):
        return False
    _, low, high, step, *_ = NUMBERS[key]
    if not low <= value <= high:
        return False
    steps = (value - low) / step
    return abs(steps - round(steps)) < 1e-7


def valid_source(state, entity_id):
    if state is None or entity_id in ("sensor.mcz_kamer", "sensor.mcz_temperatuurverschil", "climate.mcz_thermostaat"):
        return False
    attrs = state.attributes
    if attrs.get("restored") or attrs.get("mcz_virtual"):
        return False
    if entity_id.startswith("climate."):
        return attrs.get("temperature_unit", "°C") == "°C"
    if not entity_id.startswith("sensor."):
        return False
    if attrs.get("device_class") not in (None, "temperature"):
        return False
    unit = attrs.get("unit_of_measurement")
    return unit == "°C" or (unit is None and state.state in ("unknown", "unavailable"))
