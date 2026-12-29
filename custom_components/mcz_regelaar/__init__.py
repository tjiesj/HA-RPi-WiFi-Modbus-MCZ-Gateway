"""MCZ local HA integration. Installs only from YAML. No automatic ignition."""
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
from .control import Controller, number

DOMAIN='mcz_regelaar'
CONFIG_SCHEMA=vol.Schema({DOMAIN:vol.Schema({vol.Required('thermostat'):vol.Match(r'^climate[.][a-z0-9_]+$')})},extra=vol.ALLOW_EXTRA)
LOG=logging.getLogger(__name__)
SW='input_boolean.mcz_regeling'
G='sensor.mcz_gateway'
TOPIC='mcz/musa01/ha/step'


def iso(ts):
    return datetime.fromtimestamp(ts,timezone.utc).isoformat() if ts else None


class Bridge:
    def __init__(self,hass,thermostat):
        self.thermostat=thermostat
        self.h=hass
        self.logic=Controller()
        self.lock=asyncio.Lock()
        self.nonce=''
        self.last_tick=0
        self.stop_session=None

    def state(self,key):
        item=self.h.states.get(key)
        return item.state if item else 'unknown'

    def put(self,key,value,label,unit=None):
        attrs={'friendly_name':'MCZ '+label}
        if unit:
            attrs['unit_of_measurement']=unit
        self.h.states.async_set('sensor.mcz_'+key,'unknown' if value is None else str(value),attrs)

    def inputs(self,t):
        s=self.h.states.get(self.thermostat)
        room=None
        age=-1
        if s and s.state not in ('unknown','unavailable'):
            room=number(s.attributes.get('current_temperature'),5,35)
            age=int(t-s.last_reported.timestamp())
        def n(k):
            return number(self.state('input_number.mcz_'+k),0,1000) or 0
        return dict(enabled=self.state(SW)=='on',mode=self.state('input_select.mcz_modus'),
            strategy=self.state('input_select.mcz_strategie'),room=room,age=age,
            gateway=self.state(G),goal=n('doel'),step=n('stapgrootte'),hyst=n('hysteresis'),
            low=int(n('minimum')),high=int(n('maximum')),up=int(n('opregelen')),
            down=int(n('afregelen')),manual=int(n('handmatig')),timeout=int(n('timeout')))

    async def disable(self,reason):
        await self.h.services.async_call('input_boolean','turn_off',{'entity_id':SW},blocking=True)
        if reason:
            await self.h.services.async_call('persistent_notification','create',
                dict(title='MCZ-regeling gestopt',notification_id='mcz_musa01_pauze',
                     message=reason+'. Controleer het paneel. De kachel kan blijven branden.'),blocking=True)

    async def send(self,c):
        await self.h.services.async_call('mqtt','publish',
            dict(topic=TOPIC,payload=json.dumps(c,separators=(',',':')),qos=0,retain=False),blocking=True)

    def gateway(self):
        item=self.h.states.get(G)
        return dict(item.attributes) if item else {}

    async def off(self,call):
        async with self.lock:
            g=self.gateway()
            t=time.time()
            if not (call.data.get('bevestig')=='UIT' and self.state(G)=='Proef'
                    and g.get('version')=='1.2' and g.get('active') and g.get('allow_off')
                    and g.get('ready') and -2<=t-g.get('stamp',0)<5
                    and self.stop_session!=g.get('session') and not self.logic.pending):
                raise HomeAssistantError('Geen verse stabiele UIT-vrijgave of opdracht loopt al.')
            self.stop_session=g['session']
            await self.disable('')
            await self.send(dict(v='1.2',nonce=g['nonce'],session=g['session'],to=0,
                                 ts=int(t),wait=60,**{'from':g['flame']}))
            self.put('regelstatus','UIT gevraagd, controleer naloop op paneel','Regelstatus')
            self.h.loop.call_later(15,self.check_off,g['nonce'])

    @callback
    def check_off(self,nonce):
        if self.gateway().get('confirmed')!=nonce:
            self.h.async_create_task(self.disable('UIT onbevestigd, niet herhalen'))

    async def tick(self,event=None):
        if self.lock.locked():
            return
        async with self.lock:
            t=time.time()
            g=self.gateway()
            p=self.inputs(t)
            if (self.nonce==g.get('nonce') and t-self.last_tick<4.8
                    and p['gateway'] in ('Proef','Monitor')):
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
        put('proef_resterend',g.get('seconds') if p['gateway']=='Proef' else 0,'Resterende proef','s')
        online=p['gateway'] in ('Monitor','Proef') and -2<=time.time()-g.get('stamp',0)<12
        err=self.h.states.get('sensor.mcz_busfout')
        recent=err and err.attributes.get('stamp',0)>=g.get('stamp',0)
        put('modbus','OK' if online else ('Fout' if recent else 'Geen vers rapport'),'Modbus')
        put('fouten',err.attributes.get('errors') if recent else g.get('errors'),'Communicatiefouten')
        put('bevestiging','Wacht op teruglezing' if self.logic.pending else
            (err.attributes.get('result') if recent else g.get('result')),'Laatste opdracht')
        put('gatewayreden',g.get('fault') or g.get('reason') or 'Stabiel' if online else
            (err.state if recent else 'Geen verbinding'),'Gatewaycontrole')


async def async_setup(hass,config):
    b=Bridge(hass,config[DOMAIN]['thermostat'])
    hass.data[DOMAIN]=b
    async_register_admin_service(hass,DOMAIN,'normale_stop',b.off,
                                 schema=vol.Schema({vol.Required('bevestig'):'UIT'}))
    async def start(event):
        if b.state(SW)=='on':
            await b.disable('Herstart Home Assistant')
        async_track_state_change_event(hass,[G],b.tick)
        async_track_time_interval(hass,b.watchdog,timedelta(seconds=5))
        await b.tick()
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED,start)
    return True
