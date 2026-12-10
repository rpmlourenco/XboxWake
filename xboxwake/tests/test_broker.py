"""Real broker lifecycle test. Only enabled inside the isolated compose network."""
import json
import os
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock
from paho.mqtt import client as mqtt
from xboxwake.config import Config
from xboxwake.mqtt import Bridge


@unittest.skipUnless(os.environ.get("XBOXWAKE_TEST_BROKER"), "isolated broker not requested")
class BrokerLifecycleTests(unittest.TestCase):
    def wait(self, condition, bridge=None):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if bridge:
                bridge.service()
            if condition():
                return
            time.sleep(0.02)
        self.fail("Broker lifecycle condition timed out")

    def observer(self, messages):
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        ready = threading.Event()
        client.on_connect = lambda c, u, f, r, p: c.subscribe("#")
        client.on_subscribe = lambda *args: ready.set()
        client.on_message = lambda c, u, m: messages.append((m.topic, m.payload, m.retain))
        client.connect(os.environ["XBOXWAKE_TEST_BROKER"], 1883, keepalive=10)
        client.loop_start()
        self.assertTrue(ready.wait(5))
        self.addCleanup(client.loop_stop)
        self.addCleanup(client.disconnect)
        return client

    def test_discovery_live_events_and_complete_retained_cleanup(self):
        messages = []
        observer = self.observer(messages)
        config = Config.load({"controllers": [{"name": "Test", "mac": "7e:ed:8a:a3:12:03", "computer": "pc", "enabled": True}],
                              "computers": [{"id": "pc", "name": "Test PC", "mac": "10:7c:61:1f:c5:97", "availability_entities": ["button.test"]}]})
        api = Mock()
        def get(path):
            if path == "/core/api/config":
                return {"state": "RUNNING"}
            return {"data": {"host": os.environ["XBOXWAKE_TEST_BROKER"], "port": 1883, "username": "", "password": ""}}
        api.get.side_effect = get
        with tempfile.TemporaryDirectory() as directory:
            prepared = threading.Event()
            bridge = Bridge(api, config.controllers, directory, prepared)
            self.addCleanup(bridge.close)
            self.wait(bridge.connected.is_set)
            configs = set(bridge.discovery.configs())
            self.wait(lambda: configs <= {t for t, p, r in messages if p}, bridge)
            bridge.report(config.controllers[0], "pc_available")
            event_topic = bridge.discovery.base + "/7eed8aa31203/event"
            self.wait(lambda: any(t == event_topic for t, p, r in messages))
            self.assertTrue(all(not r for t, p, r in messages if t == event_topic))
            observer.publish(bridge.discovery.base + "/prepare_uninstall", "PREPARE_UNINSTALL")
            self.assertTrue(prepared.wait(5))
            self.assertTrue(bridge.cleanup())
            self.wait(lambda: configs <= {t for t, p, r in messages if p == b""})
            remaining = []
            second = self.observer(remaining)
            # Subscription ACK precedes delivery of retained messages; allow a brief drain.
            time.sleep(0.3)
            self.assertFalse(any(t.startswith(("xboxwake/", "homeassistant/")) for t, p, r in remaining))
