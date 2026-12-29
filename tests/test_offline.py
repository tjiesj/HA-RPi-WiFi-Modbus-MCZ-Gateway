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

    def async_write_ha_state(self):
        pass


def modules():
    result = {}
    for path in ("const", "config_entries", "core", "helpers.event", "helpers.service",
                 "helpers.selector", "exceptions", "components.mqtt", "components.number",
                 "components.switch", "components.select"):
        key = "homeassistant"
        parent = result.setdefault(key, ModuleType(key))
        for name in path.split("."):
            key += "." + name
            child = result.setdefault(key, ModuleType(key))
            setattr(parent, name, child)
            parent = child
    ha = result["homeassistant"]
    ha.config_entries.ConfigFlow = Flow
    ha.const.EVENT_HOMEASSISTANT_STARTED = "started"
    ha.exceptions.HomeAssistantError = RuntimeError
    ha.core.callback = lambda fn: fn
    ha.helpers.event.async_track_time_interval = Mock(return_value=Mock())
    ha.helpers.event.async_track_state_change_event = Mock()
    ha.helpers.service.async_register_admin_service = Mock()
    ha.components.switch.SwitchEntity = Entity
    ha.components.number.NumberEntity = Entity
    ha.components.select.SelectEntity = Entity
    result["voluptuous"] = Mock()
    return result


fake = modules()
with patch.dict(sys.modules, fake):
    import mcz_regelaar as app
    from mcz_regelaar import config_flow, number, select, switch


def report(**changes):
    return dict(version="1.2", active=True, ready=True, allow_off=False, fault="",
                session="session", nonce="sample", flame=2, stamp=int(time.time()),
                cooldown=0, last=0, status="IN WERKING") | changes


class Offline(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.enterContext(patch.dict(sys.modules, fake))
        self.h = Mock(data={}, loop=asyncio.get_running_loop())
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
        self.entry = SimpleNamespace(data=self.data)
        self.unsub = Mock()
        self.mqtt = fake["homeassistant.components.mqtt"]
        self.mqtt.async_subscribe = AsyncMock(return_value=self.unsub)
        self.b = app.Bridge(self.h, "climate.example", "lab/stove", ui=True)

    async def deliver(self, suffix, payload, retain=False):
        self.b.receive(SimpleNamespace(topic="lab/stove/" + suffix, payload=payload, retain=retain))
        await asyncio.sleep(0)

    async def test_flow(self):
        flow = config_flow.ConfigFlow()
        flow.hass = self.h
        flow._async_current_entries = lambda: []
        flow.async_set_unique_id = AsyncMock()
        flow._abort_if_unique_id_configured = Mock()
        flow.async_create_entry = lambda **kwargs: kwargs
        self.assertEqual((await flow.async_step_user(self.data))["data"], self.data)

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
        self.assertEqual(len(entities), 12)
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

    async def test_stop_requires_confirmation(self):
        self.b.online = True
        self.b.report = report(allow_off=True)
        with self.assertRaises(RuntimeError):
            await self.b.off(SimpleNamespace(data={}))
        call = SimpleNamespace(data={"bevestig": "UIT"})
        await self.b.off(call)
        with self.assertRaises(RuntimeError):
            await self.b.off(call)
        self.h.services.async_call.assert_awaited_once()
        self.assertEqual(json.loads(self.h.services.async_call.await_args.args[2]["payload"])["to"], 0)
        self.b.close()


if __name__ == "__main__":
    unittest.main()
