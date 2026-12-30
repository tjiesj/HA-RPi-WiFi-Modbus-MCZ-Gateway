"""Eenmalige handmatige bevestiging. Een simulator gebruikt een apart topic."""
import json
import math
import time

from homeassistant.exceptions import HomeAssistantError

from .settings import valid_report


class StartPanel:
    def __init__(self, bridge):
        self.b = bridge
        self.reset()

    def reset(self):
        self.owner = self.grant = self.session = ""
        self.deadline = 0
        self.used = ""
        self.last = None

    def capability(self, g):
        if not valid_report(g):
            return None
        if self.b.base.startswith("lab/"):
            return g.get("simulation")
        if (g.get("operation") is True and g.get("request") == "UIT"
                and g.get("status_code") == 0 and g.get("code") == 0
                and g.get("power") == 0 and g.get("special") == "NEE"):
            return g.get("ignition")
        return None

    def state(self):
        b = self.b
        g = b.gateway()
        now = time.monotonic()
        sim = self.capability(g)
        if not (b.ui and not b.closed and not b.enabled
                and isinstance(sim, dict) and sim.get("ready") is True
                and not g["active"] and not g["ready"] and not g["allow_off"]
                and not g["fault"] and not b.logic.pending
                and 0 <= time.time() - g["stamp"] < 5
                and isinstance(sim.get("grant"), str)
                and type(sim.get("seconds")) is int and 0 <= sim["seconds"] <= 300):
            return "blocked", 0
        if not sim["grant"]:
            return ("blocked" if self.owner or self.used == g["nonce"] else "basket"), 0
        if (self.grant != sim["grant"] or self.session != g["session"]
                or self.last is None or not 0 <= now-self.last <= 8):
            return "blocked", 0
        remaining = min(sim["seconds"], math.ceil(self.deadline-now))
        return ("start", remaining) if remaining > 0 else ("blocked", 0)

    def update(self, *, received=False):
        now = time.monotonic()
        g = self.b.gateway()
        sim = self.capability(g)
        if self.owner and (not isinstance(sim, dict) or g.get("session") != self.session
                or sim.get("ready") is not True or g.get("fault") or g.get("active")
                or g.get("allow_off") or g.get("ready") or not 0 <= time.time()-g.get("stamp", 0) <= 8
                or sim.get("grant") not in ("", self.grant)
                or self.b.enabled or now >= self.deadline
                or self.last is None or not 0 <= now-self.last <= 8):
            self.reset()
        if received and self.owner:
            self.last = now
        mode, remaining = self.state()
        for key, on in (("korf_bevestigen", mode == "basket"), ("start_vrij", mode == "start")):
            entity = "binary_sensor.mcz_" + key
            self.b.output(entity, "on" if on else "off")
        self.b.put("start_resterend", remaining, "Startvrijgave", "s")

    async def request(self, call, op):
        b = self.b
        async with b.lock:
            g = b.gateway()
            user = getattr(getattr(call, "context", None), "user_id", None)
            word = "LEEG" if op == "basket" else "AAN"
            if (not user or op not in ("basket", "start") or call.data.get("bevestig") != word
                    or self.state()[0] != op or (op == "start" and self.owner != user)):
                raise HomeAssistantError("Geen geldige startvrijgave of bevestiging.")
            msg = dict(op=op, nonce=g["nonce"], session=g["session"],
                       stamp=time.time(), grant=self.grant)
            simulated = b.base.startswith("lab/")
            if not simulated:
                if getattr(call.context, "parent_id", None):
                    raise HomeAssistantError("Bevestig rechtstreeks in de interface.")
                msg.update(operator=user, checked=True)
            if op == "basket":
                self.owner, self.session, self.grant = user, g["session"], g["nonce"]
                self.last = time.monotonic()
                self.deadline = self.last + 300
            else:
                self.reset()
            if op == "start" and not simulated:
                if b.start_timer:
                    b.start_timer.cancel()
                b.start_timer = b.h.loop.call_later(15, b.check_start, g["nonce"])
            self.used = g["nonce"]
            self.update()
            try:
                await b.h.services.async_call("mqtt", "publish", dict(
                    topic=b.base + ("/sim/power" if simulated else "/ha/step"), payload=json.dumps(msg),
                    retain=False, qos=0), blocking=True)
            except BaseException:
                self.reset()
                self.used = msg["nonce"]
                self.update()
                raise

    async def basket(self, call):
        await self.request(call, "basket")

    async def start(self, call):
        await self.request(call, "start")
