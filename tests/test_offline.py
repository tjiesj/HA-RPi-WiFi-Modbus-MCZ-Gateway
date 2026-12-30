"""Zelfstandige tests met synthetische HA-objecten, zonder netwerk."""
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from types import MappingProxyType, ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "custom_components"))


class Flow:
    def __init_subclass__(cls, **kwargs):
        pass


class Entity:
    hass = None

    async def async_added_to_hass(self):
        self.remove_callbacks = []

    def async_on_remove(self, remove):
        self.remove_callbacks.append(remove)

    def async_write_ha_state(self):
        pass


def modules():
    result = {}
    for path in ("const", "config_entries", "core", "helpers.event", "helpers.service",
                 "helpers.selector", "exceptions", "components.mqtt", "components.number",
                 "components.binary_sensor", "components.sensor", "components.climate", "components.switch", "components.select"):
        key = "homeassistant"
        parent = result.setdefault(key, ModuleType(key))
        for name in path.split("."):
            key += "." + name
            child = result.setdefault(key, ModuleType(key))
            setattr(parent, name, child)
            parent = child
    ha = result["homeassistant"]
    ha.helpers.entity_registry = Mock()
    registry = ha.helpers.entity_registry.async_get.return_value
    registry.async_get.return_value = registry.async_get_entity_id.return_value = None
    ha.exceptions.ConfigEntryError = RuntimeError
    ha.config_entries.ConfigFlow = Flow
    ha.const.EVENT_HOMEASSISTANT_STARTED = "started"
    ha.exceptions.HomeAssistantError = RuntimeError
    ha.core.callback = lambda fn: fn
    ha.helpers.event.async_track_time_interval = Mock(return_value=Mock())
    ha.helpers.event.async_track_state_change_event = Mock()
    ha.helpers.service.async_register_admin_service = Mock()
    ha.const.UnitOfTemperature = SimpleNamespace(CELSIUS="°C")
    ha.components.climate.ClimateEntity = Entity
    ha.components.climate.ClimateEntityFeature = SimpleNamespace(TARGET_TEMPERATURE=1)
    ha.components.climate.HVACMode = SimpleNamespace(OFF="off", HEAT="heat")
    ha.components.binary_sensor.BinarySensorEntity = Entity
    ha.components.sensor.SensorEntity = Entity
    ha.components.switch.SwitchEntity = Entity
    ha.components.number.NumberEntity = Entity
    ha.components.select.SelectEntity = Entity
    result["voluptuous"] = Mock()
    return result


fake = modules()
with patch.dict(sys.modules, fake):
    import mcz_regelaar as app
    from mcz_regelaar import binary_sensor, climate, config_flow, number, select, sensor, switch


def report(**changes):
    return dict(version="1.2", active=True, ready=True, allow_off=False, fault="",
                session="session", nonce="sample", flame=2, stamp=int(time.time()),
                cooldown=0, last=0, status="IN WERKING") | changes


class Offline(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.enterContext(patch.dict(sys.modules, fake))
        self.h = Mock(data={}, loop=asyncio.get_running_loop())
        self.h.config.units.temperature_unit = "°C"
        self.h.services.async_call = AsyncMock()
        self.h.async_create_task = asyncio.create_task
        self.h.config_entries.async_entries.return_value = []
        self.h.config_entries.async_forward_entry_setups = AsyncMock()
        self.h.config_entries.async_unload_platforms = AsyncMock(return_value=True)
        self.states = {"climate.example": SimpleNamespace(
            state="heat", attributes={"current_temperature": 20},
            last_reported=datetime.now(timezone.utc))}
        self.h.states.get.side_effect = self.states.get
        self.data = dict(thermostat="climate.example", base="lab/stove")
        self.entry = SimpleNamespace(data=self.data, options={})
        self.unsub = Mock()
        self.mqtt = fake["homeassistant.components.mqtt"]
        self.mqtt.async_subscribe = AsyncMock(return_value=self.unsub)
        self.b = app.Bridge(self.h, "climate.example", "lab/stove", ui=True)

    async def deliver(self, suffix, payload, retain=False):
        self.b.receive(SimpleNamespace(topic="lab/stove/" + suffix, payload=payload, retain=retain))
        await asyncio.sleep(0)

    def _do_feed_cleanup(self, feed):
        while feed.remove_callbacks:
            feed.remove_callbacks.pop()()

    async def setup_feed(self):
        self.assertIn("sensor", app.PLATFORMS)
        self.h.data[app.DOMAIN] = self.b
        entities = []
        await sensor.async_setup_entry(self.h, self.entry, entities.extend)
        feed = entities[0]
        feed.hass = self.h
        await feed.async_added_to_hass()
        self.mqtt.async_subscribe.assert_awaited_once_with(self.h, "lab/stove/state", feed.receive)
        self.addCleanup(self._do_feed_cleanup, feed)
        self.b.online = True
        return feed

    async def test_feed_labels_and_raw(self):
        feed = await self.setup_feed()
        self.assertFalse(feed.available)
        for raw, label in [(311, "stand 1"), (544, "stand 2"), (650, "speciale cyclus"),
                           (910, "stand 3"), (1155, "stand 4"), (1400, "stand 5")]:
            payload = json.dumps({"r1019": raw, "flame": 1, "power": 20})
            feed.receive(SimpleNamespace(payload=payload, retain=False))
            self.assertTrue(feed.available)
            self.assertEqual(feed.native_value, "Pellettoevoer " + label)
            self.assertEqual(feed.extra_state_attributes["r1019"], raw)
        feed.receive(SimpleNamespace(payload='{"r1019":0}', retain=False))
        self.assertEqual(feed.native_value,"Stilstand")
        self.assertEqual(feed.extra_state_attributes["r1019"],0)
        for raw in (999, 65535):
            feed.receive(SimpleNamespace(payload=json.dumps({"r1019": raw}), retain=False))
            self.assertEqual(feed.native_value, f"Onbekende stand ({raw})")
            self.assertEqual(feed.raw, raw)
        self.assertFalse(self.b.enabled)
        self.h.services.async_call.assert_not_called()

    async def test_feed_invalid(self):
        feed = await self.setup_feed()
        for bad in ("{}", "null", "[]", "{", '{"r1019":null}', '{"r1019":true}',
                    '{"r1019":"311"}', '{"r1019":311.5}', '{"r1019":-1}', '{"r1019":65536}'):
            feed.receive(SimpleNamespace(payload='{"r1019":311}', retain=False))
            feed.receive(SimpleNamespace(payload=bad, retain=False))
            self.assertFalse(feed.available)
            self.assertIsNone(feed.native_value)
            self.assertIsNone(feed.extra_state_attributes["r1019"])
        self.h.services.async_call.assert_not_called()

    async def test_feed_disconnect_and_unload(self):
        feed = await self.setup_feed()
        msg = SimpleNamespace(payload='{"r1019":650}', retain=False)
        feed.receive(msg)
        timer = feed._expiry
        await self.deliver("availability", "offline")
        self.assertTrue(timer.cancelled())
        feed.receive(msg)
        await self.deliver("availability", "online")
        feed.receive(SimpleNamespace(payload=msg.payload, retain=True))
        self.assertFalse(feed.available)
        feed.receive(msg)
        self.assertTrue(feed.available)
        timer = feed._expiry
        self._do_feed_cleanup(feed)
        self.assertTrue(timer.cancelled())
        self.unsub.assert_called_once()
        self.assertIsNone(self.b.feed)
        self.h.services.async_call.assert_not_called()

    async def test_feed_expiry(self):
        feed = await self.setup_feed()
        msg = SimpleNamespace(payload='{"r1019":910}', retain=False)
        feed.receive(msg)
        first = feed._expiry
        feed.receive(msg)
        self.assertTrue(first.cancelled())
        self.assertAlmostEqual(feed._expiry.when() - self.h.loop.time(), 45, delta=1)
        feed.clear()
        self.assertFalse(feed.available)
        feed.receive(msg)
        self.assertTrue(feed.available)

    async def test_native_telemetry(self):
        self.entry.data["native"] = True
        self.h.data[app.DOMAIN] = self.b
        entities=[]
        await sensor.async_setup_entry(self.h,self.entry,entities.extend)
        self.b.online=True
        self.b.telemetry(SimpleNamespace(retain=False,payload=json.dumps({"power":40,"r1019":544})))
        self.assertEqual(len(sensor.RAW),19)
        key="sensor.mcz_musa_2_0_vermogensniveau"
        self.assertEqual(self.b.listeners[key].native_value,40)
        self.assertEqual(self.b.listeners[key].native_unit_of_measurement,"%")
        self.b.telemetry()
        self.assertFalse(self.b.listeners[key].available)
        self.b.close()

    def test_registry_migration(self):
        from mcz_regelaar.diagnostics import migrate_ids
        registry = Mock()
        self.entry.entry_id = "one"
        targets = ["sensor.mcz_kamer","sensor.mcz_gateway","sensor.mcz_busfout","binary_sensor.mcz_stop_vrij"]
        rows = {name+"_2": SimpleNamespace(config_entry_id="one") for name in targets}
        registry.async_get.side_effect = rows.get
        registry.async_get_entity_id.side_effect = lambda d, p, u: next(
            (name for name in rows if name == d+".mcz_"+u.removeprefix("mcz_regelaar_diag_")+"_2"), None)
        rows["sensor.mcz_gateway"] = SimpleNamespace(config_entry_id="mqtt")
        with self.assertRaises(RuntimeError):
            migrate_ids(self.h,self.entry,registry)
        registry.async_update_entity.assert_not_called()
        del rows["sensor.mcz_gateway"]
        migrate_ids(self.h,self.entry,registry)
        for target in targets:
            registry.async_update_entity.assert_any_call(target+"_2",new_entity_id=target)
        self.assertEqual(registry.async_update_entity.call_count,4)
        self.entry.data["native"] = True
        self.states["sensor.mcz_musa_2_0_aanvraag"] = Mock()
        with self.assertRaises(RuntimeError):
            migrate_ids(self.h,self.entry,registry)

    async def test_diagnostics_recovery(self):
        await self.deliver("availability","online")
        await self.deliver("ha/error",json.dumps(dict(stamp=int(time.time())-1,reason="timeout",errors=1)))
        self.assertEqual(self.b.readings["sensor.mcz_busfout"][0],"timeout")
        await self.deliver("ha/report",json.dumps(report(active=False,sensors="native")))
        for key,value in dict(busfout="Geen fout",laatste_bijsturing="Nog geen bijsturing",
                              bevestiging="Geen opdracht",sensorroute="native").items():
            self.assertEqual(self.b.readings["sensor.mcz_"+key][0],value)

    def test_registry_repeat_and_custom_names(self):
        from mcz_regelaar.diagnostics import migrate_ids
        registry = Mock()
        self.entry.entry_id = "one"
        registry.async_get.return_value = SimpleNamespace(config_entry_id="one")
        registry.async_get_entity_id.side_effect = lambda d,p,u: (
            "sensor.custom" if u.endswith("kamer") else d+".mcz_"+u.removeprefix("mcz_regelaar_diag_"))
        migrate_ids(self.h,self.entry,registry)
        migrate_ids(self.h,self.entry,registry)
        registry.async_update_entity.assert_not_called()

    async def test_native_switch_requires_fresh_route(self):
        self.h.data[app.DOMAIN] = self.b
        flow = config_flow.ConfigFlow()
        flow.hass = self.h
        flow._get_reconfigure_entry = lambda: self.entry
        flow.async_abort = lambda **kwargs: kwargs
        flow.async_update_reload_and_abort = Mock()
        data = dict(thermostat="climate.example",native=True)
        self.b.online = True
        for r in (report(sensors="discovery"),report(sensors="native",stamp=int(time.time())-20)):
            self.b.report = r
            self.assertEqual((await flow.async_step_reconfigure(data))["reason"],"native_not_ready")
        flow.async_update_reload_and_abort.assert_not_called()
        self.b.report = report(sensors="native")
        await flow.async_step_reconfigure(data)
        flow.async_update_reload_and_abort.assert_called_once()

    async def test_native_registry(self):
        self.h.data[app.DOMAIN] = self.b
        entities = []
        for mod in (climate, switch, select, number, sensor, binary_sensor):
            await mod.async_setup_entry(self.h, self.entry, entities.extend)
        self.assertEqual(len(entities), len({e._attr_unique_id for e in entities}))
        self.assertTrue(all(e._attr_device_info == sensor.DEVICE for e in entities))
        await self.deliver("availability","online")
        await self.deliver("ha/report",json.dumps(report(active=False,software="1.3.2")))
        self.assertEqual(self.b.listeners["sensor.mcz_gatewayversie"].native_value,"1.3.2")
        self.assertTrue(self.b.listeners["binary_sensor.mcz_modbus_verbinding"].is_on)
        self.assertFalse(self.b.listeners["binary_sensor.mcz_stop_vrij"].is_on)
        self.assertFalse(set(self.b.readings) - set(self.b.listeners))
        self.h.states.async_set.assert_not_called()
        self.h.services.async_call.assert_not_called()

    async def test_flow(self):
        flow = config_flow.ConfigFlow()
        flow.hass = self.h
        flow._async_current_entries = lambda: []
        flow.async_set_unique_id = AsyncMock()
        flow._abort_if_unique_id_configured = Mock()
        flow.async_create_entry = lambda **kwargs: kwargs
        self.assertEqual((await flow.async_step_user(self.data))["data"], self.data)

    def sensor(self, value, unit="°C", age=0):
        self.states["sensor.example"] = SimpleNamespace(
            state=value, attributes={"unit_of_measurement": unit, "device_class": "temperature"},
            last_reported=datetime.fromtimestamp(time.time() - age, timezone.utc))
        self.b.thermostat = "sensor.example"

    async def test_reconfigure_offline(self):
        self.sensor("unavailable")
        flow = config_flow.ConfigFlow()
        flow.hass = self.h
        flow._get_reconfigure_entry = lambda: self.entry
        flow.async_update_reload_and_abort = Mock()
        flow.async_abort = lambda **kwargs: kwargs
        data = {"thermostat": "sensor.example"}
        await flow.async_step_reconfigure(data)
        flow.async_update_reload_and_abort.assert_called_once_with(self.entry, data_updates=data)
        self.h.data[app.DOMAIN] = self.b
        self.b.enabled = True
        self.assertEqual((await flow.async_step_reconfigure(data))["reason"], "busy")
        self.b.online = True
        await self.deliver("ha/report", json.dumps(report()))
        self.h.services.async_call.assert_not_called()

    async def test_sensor_selection_and_recovery(self):
        self.sensor("unavailable")
        flow = config_flow.ConfigFlow()
        flow.hass = self.h
        flow._async_current_entries = lambda: []
        flow.async_set_unique_id = AsyncMock()
        flow._abort_if_unique_id_configured = Mock()
        flow.async_create_entry = lambda **kwargs: kwargs
        data = dict(self.data, thermostat="sensor.example")
        self.assertEqual((await flow.async_step_user(data))["data"], data)
        self.entry.data = data
        await app.async_setup_entry(self.h, self.entry)
        bridge = self.h.data[app.DOMAIN]
        card = climate.Thermostat(bridge)
        self.assertIsNone(card.current_temperature)
        self.sensor("21.26")
        self.assertEqual(card.current_temperature, 21.3)
        self.sensor("unavailable")
        self.assertIsNone(card.current_temperature)
        self.assertFalse(bridge.enabled)
        self.h.services.async_call.assert_not_called()

    async def test_virtual_source_and_fahrenheit(self):
        self.sensor("21.0")
        state = self.states["sensor.example"]
        state.attributes["mcz_virtual"] = True
        self.assertFalse(app.valid_source(state, "sensor.example"))
        self.b.thermostat = "climate.example"
        self.h.config.units.temperature_unit = "°F"
        self.assertIsNone(self.b.inputs(time.time())["room"])

    async def test_bad_sources(self):
        self.sensor("20", "°F")
        self.assertFalse(app.valid_source(self.states["sensor.example"], "sensor.example"))
        for key in ("sensor.mcz_kamer", "climate.mcz_thermostaat", "switch.example"):
            self.assertFalse(app.valid_source(self.states["climate.example"], key))
        self.assertFalse(app.valid_source(None, "sensor.missing"))
        for raw, unit, age in [("nan", "°C", 0), ("unknown", "°C", 0), ("20", "°F", 0),
                               ("20", "°C", 301), ("20", "°C", -2), ("37", "°C", 0)]:
            self.sensor(raw, unit, age)
            self.assertIsNone(climate.Thermostat(self.b).current_temperature)
            result = app.Controller().evaluate(time.time(), report(), self.b.inputs(time.time()) |
                                               {"enabled": True, "gateway": "Proef"})
            self.assertIsNone(result["command"])

    async def test_target_and_offset(self):
        self.sensor("20.36")
        self.h.data[app.DOMAIN] = self.b
        await climate.async_setup_entry(self.h, self.entry, lambda entities: None)
        card = self.b.climate
        target = number.Setting(self.b, "doel")
        await number.Setting(self.b, "offset").async_set_native_value(-0.2)
        self.assertEqual(card.current_temperature, 20.2)
        await card.async_set_temperature(temperature=21.3)
        self.assertEqual(target.native_value, 21.3)
        await target.async_set_native_value(21.4)
        self.assertEqual(card.target_temperature, 21.4)
        for value in (25.1, 21.45, None, float("nan")):
            with self.assertRaises(RuntimeError):
                await card.async_set_temperature(temperature=value)
        with self.assertRaises(RuntimeError):
            await card.async_set_hvac_mode("heat")
        self.assertFalse(self.b.enabled)
        self.h.services.async_call.assert_not_called()

    async def test_restart_settings(self):
        await app.async_setup_entry(self.h, self.entry)
        bridge = self.h.data[app.DOMAIN]
        bridge.set_value("doel", 21.7)
        bridge.set_value("offset", -0.3)
        self.entry.options = self.h.config_entries.async_update_entry.call_args.kwargs["options"]
        self.entry.options.update(enabled=True, timeout=-1)
        await app.async_unload_entry(self.h, self.entry)
        await app.async_setup_entry(self.h, self.entry)
        bridge = self.h.data[app.DOMAIN]
        self.assertFalse(bridge.enabled)
        self.assertEqual(bridge.values["doel"], 21.7)
        self.assertEqual(bridge.values["offset"], -0.3)
        self.assertEqual(bridge.values["timeout"], 300)
        self.h.services.async_call.assert_not_called()

    async def test_invalid_topics(self):
        for topic in ("", "a/#", "+", "a//b", "lab/", "/ha", "two words"):
            with self.assertRaises(ValueError):
                app.validate_base(topic)

    async def test_lifecycle(self):
        self.assertTrue(await app.async_setup(self.h, {}))
        self.assertTrue(await app.async_setup_entry(self.h, self.entry))
        self.assertEqual([c.args[1] for c in self.mqtt.async_subscribe.await_args_list],
                         ["lab/stove/availability", "lab/stove/ha/report", "lab/stove/ha/error"])
        self.assertFalse(await app.async_setup_entry(self.h, self.entry))
        self.assertTrue(await app.async_unload_entry(self.h, self.entry))
        self.assertEqual(self.unsub.call_count, 3)
        self.assertNotIn(app.DOMAIN, self.h.data)
        self.h.services.async_call.assert_not_awaited()

    async def test_setup_failure_cleanup(self):
        self.mqtt.async_subscribe.side_effect = [self.unsub, RuntimeError("offline")]
        with self.assertRaises(RuntimeError):
            await app.async_setup_entry(self.h, self.entry)
        self.unsub.assert_called_once()
        self.assertNotIn(app.DOMAIN, self.h.data)

    async def test_yaml_compatibility(self):
        self.assertTrue(await app.async_setup(self.h, {app.DOMAIN: {"thermostat": "climate.example"}}))
        bridge = self.h.data[app.DOMAIN]
        self.assertEqual(bridge.base, "mcz/musa01")
        self.states[app.G] = SimpleNamespace(state="Monitor", attributes=MappingProxyType(report()))
        self.assertEqual(bridge.gateway()["version"], "1.2")
        self.assertFalse(await app.async_setup_entry(self.h, self.entry))

    async def test_controls(self):
        self.h.data[app.DOMAIN] = self.b
        entities = []
        for module in (switch, number, select):
            await module.async_setup_entry(self.h, self.entry, entities.extend)
        self.assertEqual(len(entities), 13)
        self.assertFalse(entities[0].is_on)
        await entities[1].async_set_native_value(21.5)
        await entities[-1].async_select_option("Incrementeel")
        inputs = self.b.inputs(time.time())
        self.assertEqual((inputs["room"], inputs["goal"], inputs["strategy"]), (20, 21.5, "Incrementeel"))
        await entities[0].async_turn_on()
        with self.assertRaises(RuntimeError):
            await entities[1].async_set_native_value(23)
        await entities[0].async_turn_off()

    async def test_no_command(self):
        await self.deliver("availability", "online", True)
        await self.deliver("ha/report", json.dumps(report()), True)
        self.assertFalse(self.b.gateway())
        for data in (report(active=False), report(version="1.3"), report(ready="true"),
                     report(stamp=0), report(session=""), report(allow_off=1)):
            self.b.enabled = True
            await self.deliver("ha/report", json.dumps(data))
            self.assertFalse(self.b.enabled)
        self.assertFalse(any(c.args[0] == "mqtt" for c in self.h.services.async_call.await_args_list))

    async def test_single_step(self):
        self.b.online = self.b.enabled = True
        await self.deliver("ha/report", json.dumps(report()))
        await self.deliver("ha/report", json.dumps(report()))
        self.h.services.async_call.assert_awaited_once()
        domain, service, message = self.h.services.async_call.await_args.args
        self.assertEqual((domain, service, message["topic"]), ("mqtt", "publish", "lab/stove/ha/step"))
        cmd = json.loads(message["payload"])
        self.assertEqual((cmd["v"], cmd["from"], cmd["to"]), ("1.2", 2, 3))
        self.assertFalse(message["retain"])
        await self.deliver("availability", "offline")
        self.assertFalse(self.b.enabled)

    async def test_fast_reconnect(self):
        self.b.online = self.b.enabled = True
        for suffix, payload in [("availability", "offline"), ("availability", "online"),
                                ("ha/report", json.dumps(report()))]:
            self.b.receive(SimpleNamespace(topic="lab/stove/" + suffix, payload=payload, retain=False))
        await asyncio.sleep(0)
        self.assertFalse(self.b.enabled)
        self.assertFalse(any(c.args[0] == "mqtt" for c in self.h.services.async_call.await_args_list))

    async def test_missing_temperature(self):
        self.states.clear()
        self.b.online = self.b.enabled = True
        await self.deliver("ha/report", json.dumps(report()))
        self.h.services.async_call.assert_not_called()

    def action(self, word, user="admin"):
        return SimpleNamespace(data={"bevestig": word}, context=SimpleNamespace(user_id=user))

    def lab(self, grant="", seconds=0):
        self.b.online = True
        self.b.report = report(active=False, ready=False, flame=0, nonce="new" if grant else "sample",
                               simulation=dict(ready=True, grant=grant, seconds=seconds))
        self.b.panel.update(received=True)

    async def test_basket_owner_and_consumption(self):
        self.lab()
        panel = self.b.panel
        for action, call in ((panel.start, self.action("AAN")), (panel.basket, self.action("nee")),
                             (panel.basket, self.action("LEEG", None))):
            with self.assertRaises(RuntimeError):
                await action(call)
        await panel.basket(self.action("LEEG"))
        self.lab("sample", 295)
        self.assertEqual(panel.state(), ("start", 295))
        with self.assertRaises(RuntimeError):
            await panel.start(self.action("AAN", "other"))
        await panel.start(self.action("AAN"))
        with self.assertRaises(RuntimeError):
            await panel.start(self.action("AAN"))
        calls = self.h.services.async_call.await_args_list
        self.assertEqual([json.loads(c.args[2]["payload"])["op"] for c in calls], ["basket", "start"])
        for c in calls:
            self.assertEqual(c.args[2]["topic"], "lab/stove/sim/power")
            self.assertFalse(c.args[2]["retain"])
        self.assertFalse(self.b.enabled)

    async def test_no_production_start(self):
        self.lab()
        self.b.base = app.DEFAULT_BASE
        with self.assertRaises(RuntimeError):
            await self.b.panel.basket(self.action("LEEG"))
        self.b.base = "lab/stove"
        self.b.report = report(active=False)
        with self.assertRaises(RuntimeError):
            await self.b.panel.basket(self.action("LEEG"))
        self.h.services.async_call.assert_not_called()

    async def test_arm_lost_on_disconnect(self):
        self.lab()
        await self.b.panel.basket(self.action("LEEG"))
        self.lab("sample", 295)
        await self.deliver("availability", "offline")
        self.lab("sample", 290)
        self.assertEqual(self.b.panel.state(), ("blocked", 0))
        self.assertFalse(self.b.panel.owner)

    async def test_start_uncertain(self):
        self.lab()
        await self.b.panel.basket(self.action("LEEG"))
        self.lab("sample", 295)
        self.h.services.async_call.side_effect = OSError("offline")
        with self.assertRaises(OSError):
            await self.b.panel.start(self.action("AAN"))
        self.assertFalse(self.b.panel.owner)
        with self.assertRaises(RuntimeError):
            await self.b.panel.start(self.action("AAN"))
        self.assertEqual(self.h.services.async_call.await_count, 2)

    async def test_stop_only(self):
        self.b.online = True
        self.b.report = report(active=False, allow_off=True, stop_only=True)
        self.assertEqual(self.b.state(app.G), "Stopproef")
        self.assertFalse(self.b.enabled)
        with self.assertRaises(RuntimeError):
            await self.b.off(self.action("AAN"))
        with self.assertRaises(RuntimeError):
            await self.b.off(self.action("UIT"))
        await self.b.off(self.action("NORMALE STOP"))
        self.assertFalse(self.b.enabled)
        msg = self.h.services.async_call.await_args.args[2]
        self.assertEqual(json.loads(msg["payload"])["to"], 0)
        self.b.close()

    async def test_stop_requires_confirmation(self):
        self.b.online = True
        self.b.report = report(allow_off=True)
        with self.assertRaises(RuntimeError):
            await self.b.off(SimpleNamespace(data={}))
        call = SimpleNamespace(data={"bevestig": "NORMALE STOP"})
        await self.b.off(call)
        with self.assertRaises(RuntimeError):
            await self.b.off(call)
        self.h.services.async_call.assert_awaited_once()
        self.assertEqual(json.loads(self.h.services.async_call.await_args.args[2]["payload"])["to"], 0)
        self.b.close()


if __name__ == "__main__":
    unittest.main()
