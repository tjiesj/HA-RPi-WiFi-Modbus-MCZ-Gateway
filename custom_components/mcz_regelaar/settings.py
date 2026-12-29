"""Gedeelde validatie voor de configuratie en het MQTT-contract."""
from collections.abc import Mapping
import re

DOMAIN = "mcz_regelaar"
DEFAULT_BASE = "mcz/musa01"
PROTOCOL = "1.2"
NUMBERS = {
    # sleutel: naam, minimum, maximum, stap, beginwaarde, eenheid
    "doel": ("Doeltemperatuur", 15, 25, 0.5, 22, "°C"),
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
            and isinstance(g.get("fault"), str)
            and all(type(g.get(k)) is bool for k in ("active", "ready", "allow_off"))
            and all(isinstance(g.get(k), str) and g[k].strip() for k in ("session", "nonce"))
            and all(type(g.get(k)) is int and g[k] >= 0 for k in ("stamp", "cooldown", "last", "flame")))
