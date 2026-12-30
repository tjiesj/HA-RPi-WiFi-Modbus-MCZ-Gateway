"""MCZ local HA integration. Config entry or legacy YAML. No automatic ignition."""
import asyncio
from datetime import datetime, timedelta, timezone
import json
import logging
import time
import voluptuous as vol
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_time_interval, async_track_state_change_event
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.exceptions import HomeAssistantError
from .startproef import StartPanel
from .control import Controller, number as parse_number

from .settings import CHOICES, DEFAULT_BASE, DOMAIN, NUMBERS, PROTOCOL, valid_report, validate_base, valid_setting, valid_source

PLATFORMS = ["switch", "number", "select", "climate", "sensor"]
CONFIG_SCHEMA=vol.Schema({DOMAIN:vol.Schema({vol.Required('thermostat'):vol.Match(r'^climate[.][a-z0-9_]+$')})},extra=vol.ALLOW_EXTRA)
LOG=logging.getLogger(__name__)
SW='input_boolean.mcz_regeling'
G='sensor.mcz_gateway'



def iso(ts):
    return datetime.fromtimestamp(ts,timezone.utc).isoformat() if ts else None


class Bridge:
    def __init__(self, hass, thermostat, base=DEFAULT_BASE, *, ui=False):
        self.ui = ui
        self.base = validate_base(base)
        self.enabled = False
        self.switch = None
        self.entry = None
        self.climate = None
        self.feed = None
        self.goal_entity = None
        self.values = {k: v[4] for k, v in NUMBERS.items()}
        self.values.update({k: v[0] for k, v in CHOICES.items()})
        self.online = False
        self.report = {}
        self.closed = False
        self.cleanup = []
        self.outputs = set()
        self.timer = None
        self.thermostat=thermostat
        self.h=hass
        self.logic=Controller()
        self.lock=asyncio.Lock()
        self.nonce=''
        self.last_tick=0
        self.stop_session=None
        self.panel = StartPanel(self)

    def refresh_climate(self):
        if self.climate and self.climate.hass:
            self.climate.async_write_ha_state()

    def set_value(self, key, value):
        if self.enabled or self.closed or not valid_setting(key, value):
            raise HomeAssistantError("Zet de regeling uit en controleer de waarde.")
        self.values[key] = value
        if self.entry is not None:
            self.h.config_entries.async_update_entry(self.entry, options=dict(self.values))
        if key == "doel" and self.goal_entity and self.goal_entity.hass:
            self.goal_entity.async_write_ha_state()
        self.refresh_climate()

    def state(self,key):
        if self.ui:
            if key == SW:
                return "on" if self.enabled else "off"
            if key == G:
                if not self.online or not self.report:
                    return "unavailable"
                if self.report.get("stop_only") is True and not self.report["active"]:
                    return "Stopproef"
                return "Proef" if self.report["active"] else "Monitor"
            return self.values[key.split(".mcz_", 1)[1]]
        item=self.h.states.get(key)
        return item.state if item else 'unknown'

    def put(self,key,value,label,unit=None):
        self.outputs.add('sensor.mcz_'+key)
        attrs={'friendly_name':'MCZ '+label, 'mcz_virtual': True}
        if unit:
            attrs['unit_of_measurement']=unit
        self.h.states.async_set('sensor.mcz_'+key,'unknown' if value is None else str(value),attrs)

    def inputs(self,t):
        s=self.h.states.get(self.thermostat)
        room=None
        age=-1
        if valid_source(s, self.thermostat) and s.state not in ('unknown','unavailable'):
            raw = s.state if self.thermostat.startswith("sensor.") else s.attributes.get("current_temperature")
            value = parse_number(raw, 5, 35)
            elapsed = t - s.last_reported.timestamp()
            age = int(elapsed) if elapsed >= 0 else -1
            if self.ui and self.thermostat.startswith("climate.") and self.h.config.units.temperature_unit != "°C":
                value = None
            if value is not None and age >= 0:
                room = parse_number(round(value + self.values["offset"], 1), 5, 35) if self.ui else value
        def n(k):
            return parse_number(self.state('input_number.mcz_'+k),0,1000) or 0
        return dict(enabled=self.state(SW)=='on',mode=self.state('input_select.mcz_modus'),
            strategy=self.state('input_select.mcz_strategie'),room=room,age=age,
            gateway=self.state(G),goal=n('doel'),step=n('stapgrootte'),hyst=n('hysteresis'),
            low=int(n('minimum')),high=int(n('maximum')),up=int(n('opregelen')),
            down=int(n('afregelen')),manual=int(n('handmatig')),timeout=int(n('timeout')))

    async def disable(self,reason):
        if self.ui:
            self.enabled = False
            self.refresh_climate()
            if self.switch and self.switch.hass:
                self.switch.async_write_ha_state()
        else:
            await self.h.services.async_call('input_boolean','turn_off',{'entity_id':SW},blocking=True)
        if reason:
            await self.h.services.async_call('persistent_notification','create',
                dict(title='MCZ-regeling gestopt',notification_id='mcz_musa01_pauze',
                     message=reason+'. Controleer het paneel. De kachel kan blijven branden.'),blocking=True)

    async def send(self,c):
        if self.closed:
            return
        await self.h.services.async_call('mqtt','publish',
            dict(topic=self.base+'/ha/step',payload=json.dumps(c,separators=(',',':')),qos=0,retain=False),blocking=True)

    def gateway(self):
        if self.ui:
            return dict(self.report) if self.online else {}
        item=self.h.states.get(G)
        return dict(item.attributes) if item and valid_report(item.attributes) else {}

    def stop_allowed(self, g, t):
        if not valid_report(g):
            return False
        mode = self.state(G)
        permit = ((mode == "Proef" and g["active"]) or
                  (self.ui and mode == "Stopproef" and g.get("stop_only") is True
                   and not g["active"]))
        return (not self.closed and permit and not g["fault"] and 1 <= g["flame"] <= 5
                and g["allow_off"] and g["ready"] and -2 <= t-g["stamp"] < 5
                and self.stop_session != g["session"] and not self.logic.pending)

    async def off(self,call):
        async with self.lock:
            g=self.gateway()
            t=time.time()
            if call.data.get("bevestig") != "NORMALE STOP" or not self.stop_allowed(g, t):
                raise HomeAssistantError('Geen verse stabiele UIT-vrijgave of opdracht loopt al.')
            self.stop_session=g['session']
            await self.disable('')
            cmd = dict(v=PROTOCOL, nonce=g['nonce'], session=g['session'], to=0,
                       ts=int(t), wait=60, **{'from': g['flame']})
            if g.get("stop_only") is True:
                cmd["intent"] = "normal_stop"
            await self.send(cmd)
            self.put('regelstatus','UIT gevraagd, controleer naloop op paneel','Regelstatus')
            if self.timer:
                self.timer.cancel()
            self.timer = self.h.loop.call_later(15,self.check_off,g['nonce'])

    @callback
    def check_off(self,nonce):
        if not self.closed and self.gateway().get('confirmed')!=nonce:
            self.h.async_create_task(self.disable('UIT onbevestigd, niet herhalen'))

    async def tick(self,event=None):
        if self.closed or self.lock.locked():
            return
        async with self.lock:
            t=time.time()
            g=self.gateway()
            p=self.inputs(t)
            if (not self.logic.held and self.nonce==g.get('nonce') and t-self.last_tick<4.8
                    and p['gateway'] in ('Proef','Monitor','Stopproef')):
                return
            self.nonce=g.get('nonce')
            self.last_tick=t
            try:
                if self.stop_session and self.stop_session==g.get('session') and p['enabled']:
                    await self.disable('UIT aangevraagd in deze sessie')
                    return
                r=self.logic.evaluate(t,g,p)
                self.display(r,p,g)
                if r['disable']:
                    await self.disable(r['reason'])
                elif r['command'] and self.state(SW)=='on':
                    await self.send(r['command'])
            except Exception:
                LOG.exception('MCZ-regeling onderbroken')
                self.logic.held='Interne fout'
                if self.state(SW)=='on':
                    await self.disable('Interne fout of MQTT-publicatie mislukt')

    async def watchdog(self,now):
        if time.time()-self.last_tick>=8:
            await self.tick()

    def display(self,r,p,g):
        put=self.put
        if self.ui:
            self.refresh_climate()
            put("kamer", p["room"] if 0 <= p["age"] < p["timeout"] else None, "Kamertemperatuur", "°C")
            fresh = g and -2 <= time.time() - g["stamp"] <= 12
            self.h.states.async_set(G, self.state(G) if fresh else "unavailable", g if fresh else {})
            allowed = self.stop_allowed(g, time.time())
            self.panel.update()
            self.h.states.async_set("binary_sensor.mcz_stop_vrij", "on" if allowed else "off")
            self.outputs.add("binary_sensor.mcz_stop_vrij")
            self.outputs.add(G)
        put('berekend_advies',r['advice'],'Berekend advies')
        put('berekende_stap',('Stand behouden' if r['next']==g.get('flame') else 'Vlam '+str(r['next']))
            if r['next'] else 'Geen geldig advies','Volgende stap')
        put('regelstatus',r['reason'],'Regelstatus')
        put('wachttijd',r['wait'],'Resterende wachttijd','s')
        put('laatste_bijsturing',iso(g.get('last')),'Laatste bijsturing')
        put('laatste_blokkering',r['block'],'Laatste blokkering')
        put('laatste_blokkering_tijd',iso(r['block_time']),'Tijdstip blokkering')
        put('temperatuurverschil',r['delta'],'Doel min kamer','°C')
        put('meetleeftijd',p['age'] if p['age']>=0 else None,'Leeftijd thermostaat-rapport','s')
        put('sim_proportioneel',r['prop'],'Simulatie proportioneel')
        put('sim_incrementeel',r['inc'],'Simulatie incrementeel')
        put('proef_resterend',g.get('seconds') if p['gateway'] in ('Proef', 'Stopproef') else 0,'Resterende proef','s')
        online=p['gateway'] in ('Monitor','Proef','Stopproef') and -2<=time.time()-g.get('stamp',0)<12
        err=self.h.states.get('sensor.mcz_busfout')
        recent=err and err.attributes.get('stamp',0)>=g.get('stamp',0)
        put('modbus','OK' if online else ('Fout' if recent else 'Geen vers rapport'),'Modbus')
        put('fouten',err.attributes.get('errors') if recent else g.get('errors'),'Communicatiefouten')
        put('bevestiging','Wacht op teruglezing' if self.logic.pending else
            (err.attributes.get('result') if recent else g.get('result')),'Laatste opdracht')
        put('gatewayreden',g.get('fault') or g.get('reason') or 'Stabiel' if online else
            (err.state if recent else 'Geen verbinding'),'Gatewaycontrole')



    @callback
    def receive(self, msg):
        if self.closed:
            return
        if msg.topic == self.base + "/availability":
            self.online = msg.payload == "online"
            if not self.online:
                self.report = {}
                if self.feed is not None:
                    self.feed.clear()
        elif msg.topic == self.base + "/ha/report":
            if msg.retain or not self.online:
                return
            try:
                data = json.loads(msg.payload)
            except (ValueError, RecursionError):
                data = None
            self.report = data if valid_report(data) else {}
        elif msg.topic == self.base + "/ha/error":
            self.report = {}
            try:
                error = json.loads(msg.payload)
            except (ValueError, RecursionError):
                error = None
            if isinstance(error, dict) and type(error.get("stamp")) is int:
                self.h.states.async_set("sensor.mcz_busfout", str(error.get("reason"))[:180], error)
                self.outputs.add("sensor.mcz_busfout")
        else:
            return
        if self.ui:
            self.panel.update(received=msg.topic == self.base + "/ha/report")
        # MQTT-callbacks kunnen elkaar inhalen voordat de geplande tick loopt.
        if self.enabled and (not self.report or not self.report["active"]
                             or self.report["fault"]
                             or not -2 <= time.time() - self.report["stamp"] <= 12):
            self.logic.held = "Gatewayrapport onderbroken of niet vrijgegeven"
        self.h.async_create_task(self.tick())

    @callback
    def refresh_buttons(self, now):
        if not self.closed:
            self.panel.update()
            allowed = self.stop_allowed(self.gateway(), time.time())
            self.h.states.async_set("binary_sensor.mcz_stop_vrij", "on" if allowed else "off")

    def register(self):
        if self.ui:
            self.cleanup.append(async_track_time_interval(
                self.h, self.refresh_buttons, timedelta(seconds=1)))
            for name, handler, word in (("bevestig_korf", self.panel.basket, "LEEG"),
                                        ("startproef", self.panel.start, "AAN")):
                async_register_admin_service(self.h, DOMAIN, name, handler,
                    schema=vol.Schema({vol.Required("bevestig"): word}))
                self.cleanup.append(lambda n=name: self.h.services.async_remove(DOMAIN, n))
        async_register_admin_service(self.h, DOMAIN, "normale_stop", self.off,
                                     schema=vol.Schema({vol.Required("bevestig"): "NORMALE STOP"}))
        self.cleanup.append(lambda: self.h.services.async_remove(DOMAIN, "normale_stop"))

    def close(self):
        self.closed = True
        self.panel.reset()
        self.enabled = False
        if self.timer:
            self.timer.cancel()
        for remove in reversed(self.cleanup):
            remove()
        for entity in self.outputs:
            self.h.states.async_remove(entity)


async def async_setup(hass, config):
    if DOMAIN not in config:
        return True
    if DOMAIN in hass.data or hass.config_entries.async_entries(DOMAIN):
        LOG.error("Kies één configuratieroute voor MCZ")
        return False
    b = Bridge(hass, config[DOMAIN]["thermostat"])
    hass.data[DOMAIN] = b
    b.register()

    async def start(event):
        if b.state(SW) == "on":
            await b.disable("Herstart Home Assistant")
        async_track_state_change_event(hass, [G], b.tick)
        async_track_time_interval(hass, b.watchdog, timedelta(seconds=5))
        await b.tick()

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, start)
    return True


async def async_setup_entry(hass, entry):
    from homeassistant.components import mqtt

    if DOMAIN in hass.data:
        return False
    b = Bridge(hass, entry.data["thermostat"], entry.data["base"], ui=True)
    b.entry = entry
    for key, value in entry.options.items():
        if valid_setting(key, value):
            b.values[key] = value
    hass.data[DOMAIN] = b
    try:
        for suffix in ("availability", "ha/report", "ha/error"):
            b.cleanup.append(await mqtt.async_subscribe(hass, f"{b.base}/{suffix}", b.receive))
        b.register()
        b.cleanup.append(async_track_time_interval(hass, b.watchdog, timedelta(seconds=5)))
        await b.tick()
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        b.close()
        hass.data.pop(DOMAIN)
        raise
    return True


async def async_unload_entry(hass, entry):
    b = hass.data[DOMAIN]
    async with b.lock:
        b.enabled = False
        if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
            return False
        b.close()
        hass.data.pop(DOMAIN)
    return True
