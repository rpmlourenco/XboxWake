import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock, patch

from xboxwake.config import Config
from xboxwake.detection import Attempts, probe_source
from xboxwake.mqtt import Bridge, Discovery
from xboxwake.wake import Wake


def options():
    return {"controllers": [{"name": "Xbox", "mac": "7e:ed:8a:a3:12:03", "computer": "pc", "enabled": True}],
            "computers": [{"id": "pc", "name": "PC", "mac": "10:7c:61:1f:c5:97",
                           "availability_entities": ["button.pc_shutdown", "button.pc_sleep"]}]}


def frame(mac="7e:ed:8a:a3:12:03", frame_control=0x40, radiotap_length=8):
    radio = b"\x00\x00" + struct.pack("<H", radiotap_length) + b"\x00" * (radiotap_length - 4)
    header = struct.pack("<HH", frame_control, 0) + b"\xff" * 6 + bytes.fromhex(mac.replace(":", "")) + b"\xff" * 6 + b"\x00\x00"
    return radio + header


class ConfigTests(unittest.TestCase):
    def test_poc_configuration(self):
        config = Config.load(options())
        self.assertEqual(config.channel, 165)
        self.assertEqual(config.controllers[0].computer, "pc")

    def test_rejects_bad_addresses_duplicates_and_missing_status(self):
        for change in ("mac", "duplicate", "unknown_pc", "empty_entities", "wrong_domain", "multicast"):
            with self.subTest(change=change):
                data = options()
                if change == "mac": data["controllers"][0]["mac"] = "aa; shell"
                if change == "duplicate": data["controllers"] *= 2
                if change == "unknown_pc": data["controllers"][0]["computer"] = "missing"
                if change == "empty_entities": data["computers"][0]["availability_entities"] = []
                if change == "wrong_domain": data["computers"][0]["availability_entities"] = ["sensor.pc"]
                if change == "multicast": data["computers"][0]["mac"] = "ff:ff:ff:ff:ff:ff"
                with self.assertRaises(ValueError): Config.load(data)


class DetectionTests(unittest.TestCase):
    def test_observed_probe_request_and_variable_radiotap(self):
        self.assertEqual(probe_source(frame()), "7e:ed:8a:a3:12:03")
        self.assertEqual(probe_source(frame(radiotap_length=32)), "7e:ed:8a:a3:12:03")
        self.assertEqual(probe_source(frame(frame_control=0x0840)), "7e:ed:8a:a3:12:03")

    def test_rejects_truncation_other_frames_and_protocol_versions(self):
        packet = frame()
        for length in range(len(packet)):
            self.assertIsNone(probe_source(packet[:length]))
        for control in (0x80, 0x88, 0x41):
            self.assertIsNone(probe_source(frame(frame_control=control)))
        self.assertIsNone(probe_source(b"\x01" + packet[1:]))

    def test_retransmissions_and_long_running_search_do_not_retrigger(self):
        attempts = Attempts(12, 90)
        self.assertTrue(attempts.accept("controller", 0))
        for i in range(1, 100):
            self.assertFalse(attempts.accept("controller", i * 3.4))
        self.assertTrue(attempts.accept("controller", 400))

    def test_new_attempt_inside_cooldown_and_multiple_controllers(self):
        attempts = Attempts(12, 90)
        self.assertTrue(attempts.accept("a", 0))
        self.assertFalse(attempts.accept("a", 20))
        self.assertTrue(attempts.accept("b", 20))
        self.assertTrue(attempts.accept("a", 100))


class WakeTests(unittest.TestCase):
    def setUp(self):
        self.computer = Config.load(options()).computers["pc"]
        self.api = Mock()
        self.send = Mock()
        self.now = 0
        self.wake = Wake(self.api, self.send, clock=lambda: self.now)

    def states(self, first="unavailable", second="unavailable", core="RUNNING"):
        self.api.get.side_effect = [{"state": core},
                                    {"entity_id": "button.pc_shutdown", "state": first},
                                    {"entity_id": "button.pc_sleep", "state": second}]

    def test_all_commands_unavailable_wakes_once(self):
        self.states()
        self.assertEqual(self.wake.attempt(self.computer, 90), "wake_sent")
        self.send.assert_called_once_with(self.computer)
        self.now = 15
        self.assertEqual(self.wake.attempt(self.computer, 90), "cooldown")
        self.send.assert_called_once()

    def test_any_available_command_blocks_wake(self):
        for state in ("unknown", "2026-12-10T18:00:00+00:00", "on", "off"):
            with self.subTest(state=state):
                self.states(second=state)
                self.assertEqual(self.wake.attempt(self.computer, 90), "pc_available")
        self.send.assert_not_called()

    def test_ha_startup_network_failure_missing_or_mismatched_entity_blocks(self):
        self.states(core="STARTING")
        self.assertEqual(self.wake.attempt(self.computer, 90), "ha_not_ready")
        self.api.get.side_effect = OSError("private detail must never be logged")
        self.assertEqual(self.wake.attempt(self.computer, 90), "check_or_send_failed")
        for state in ({}, {"entity_id": "other", "state": "unavailable"}):
            self.api.get.side_effect = [{"state": "RUNNING"}, state]
            self.assertEqual(self.wake.attempt(self.computer, 90), "status_unknown")
        self.send.assert_not_called()

    def test_prepare_uninstall_cancels_pending_wake(self):
        self.states()
        self.assertEqual(self.wake.attempt(self.computer, 90, cancelled=lambda: True), "cancelled")
        self.send.assert_not_called()

    def test_shared_computer_cooldown_does_not_depend_on_controller(self):
        self.states()
        self.wake.attempt(self.computer, 90)
        self.assertEqual(self.wake.attempt(self.computer, 90), "cooldown")
        self.assertEqual(self.api.get.call_count, 3)

    def test_magic_packet_contains_ethernet_mac_not_controller_mac(self):
        with patch("xboxwake.wake.socket.socket") as factory:
            sock = factory.return_value.__enter__.return_value
            Wake.send(self.computer)
            packet, address = sock.sendto.call_args.args
            self.assertEqual(len(packet), 102)
            self.assertEqual(packet, b"\xff" * 6 + bytes.fromhex("107c611fc597") * 16)
            self.assertEqual(address, ("255.255.255.255", 9))


class MqttTests(unittest.TestCase):
    def test_discovery_uses_stable_unique_ids_and_distinct_event_state_topics(self):
        config = Config.load(options())
        first = Discovery("installation", config.controllers)
        self.assertEqual(first.configs(), Discovery("installation", config.controllers).configs())
        configs = first.configs()
        self.assertEqual(len(configs), 4)
        event = next(v for k, v in configs.items() if k.startswith("homeassistant/event/"))
        self.assertEqual(event["event_types"], ["wake_attempt"])
        self.assertTrue(event["state_topic"].endswith("/event"))
        self.assertTrue(set(configs) <= first.topics())

    @patch("xboxwake.mqtt.mqtt.Client")
    def test_cleanup_removes_old_configurations_and_telemetry(self, factory):
        with tempfile.TemporaryDirectory() as path:
            directory = Path(path)
            old = "homeassistant/event/xboxwake_removed/config"
            (directory / "mqtt-topics.json").write_text(json.dumps([old]), encoding="utf-8")
            api = Mock()
            api.get.return_value = {"data": {"host": "broker", "port": 1883, "username": "u", "password": "hidden"}}
            bridge = Bridge(api, Config.load(options()).controllers, directory, Mock())
            bridge.connected.set()
            api.get.return_value = {"state": "RUNNING"}
            client = factory.return_value
            info = client.publish.return_value
            info.rc = 0
            info.is_published.return_value = True
            self.assertTrue(bridge.cleanup())
            self.assertFalse(bridge.advertise)
            published = {call.args[0] for call in client.publish.call_args_list}
            self.assertIn(old, published)
            self.assertEqual(published, bridge.topics)
            for call in client.publish.call_args_list:
                self.assertEqual(call.args[1], "")
                self.assertTrue(call.kwargs["retain"])
            bridge.close()

    @patch("xboxwake.mqtt.mqtt.Client")
    def test_disconnected_events_are_dropped_and_retained_cleanup_commands_ignored(self, factory):
        with tempfile.TemporaryDirectory() as path:
            api = Mock()
            api.get.return_value = {"data": {"host": "broker", "port": 1883, "username": "u", "password": "hidden"}}
            prepare = Mock()
            config = Config.load(options())
            bridge = Bridge(api, config.controllers, path, prepare)
            bridge.report(config.controllers[0], "wake_sent")
            factory.return_value.publish.assert_not_called()
            message = Mock(topic=bridge.discovery.base + "/prepare_uninstall", payload=b"PREPARE_UNINSTALL", retain=True)
            bridge.on_message(None, None, message)
            prepare.set.assert_not_called()
            message.retain = False
            bridge.on_message(None, None, message)
            prepare.set.assert_called_once()
            bridge.close()

    @patch("xboxwake.mqtt.mqtt.Client")
    def test_cleanup_refuses_to_lose_discovery_when_home_assistant_is_offline(self, factory):
        with tempfile.TemporaryDirectory() as path:
            api = Mock()
            api.get.return_value = {"data": {"host": "broker", "port": 1883, "username": "u", "password": "hidden"}}
            bridge = Bridge(api, Config.load(options()).controllers, path, Mock())
            bridge.connected.set()
            api.get.return_value = {"state": "STARTING"}
            self.assertFalse(bridge.cleanup())
            factory.return_value.publish.assert_not_called()
            self.assertTrue(bridge.manifest.exists())
            bridge.close()

    @patch("xboxwake.mqtt.mqtt.Client")
    def test_event_publications_never_retained(self, factory):
        with tempfile.TemporaryDirectory() as path:
            api = Mock()
            api.get.return_value = {"data": {"host": "broker", "port": 1883, "username": "u", "password": "hidden"}}
            config = Config.load(options())
            bridge = Bridge(api, config.controllers, path, Mock())
            bridge.connected.set()
            factory.return_value.publish.return_value.rc = 0
            bridge.report(config.controllers[0], "wake_sent")
            event, state = factory.return_value.publish.call_args_list
            self.assertFalse(event.kwargs["retain"])
            self.assertTrue(state.kwargs["retain"])
            bridge.close()


if __name__ == "__main__":
    unittest.main()
