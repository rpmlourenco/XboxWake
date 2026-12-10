import struct
import unittest
from unittest.mock import Mock, patch

from xboxwake.config import Config
from xboxwake.detection import Attempts, probe_source
from xboxwake.wake import Wake


def options():
    return {"controllers": [{"name": "Xbox", "mac": "7e:ed:8a:a3:12:03", "computer": "pc", "enabled": True}],
            "computers": [{"id": "pc", "name": "PC", "mac": "10:7c:61:1f:c5:97"}]}


def frame(mac="7e:ed:8a:a3:12:03", frame_control=0x40, radiotap_length=8):
    radio = b"\x00\x00" + struct.pack("<H", radiotap_length) + b"\x00" * (radiotap_length - 4)
    header = struct.pack("<HH", frame_control, 0) + b"\xff" * 6 + bytes.fromhex(mac.replace(":", "")) + b"\xff" * 6 + b"\x00\x00"
    return radio + header


class ConfigTests(unittest.TestCase):
    def test_poc_configuration(self):
        config = Config.load(options())
        self.assertEqual(config.channel, 165)
        self.assertEqual(config.controllers[0].computer, "pc")

    def test_legacy_silence_setting_cannot_restore_sliding_block(self):
        data = options()
        data["silence_seconds"] = 12
        self.assertEqual(Config.load(data).minimum_interval, 1)

    def test_rejects_bad_addresses_duplicates_and_unknown_computer(self):
        for change in ("mac", "duplicate", "unknown_pc", "multicast"):
            with self.subTest(change=change):
                data = options()
                if change == "mac": data["controllers"][0]["mac"] = "aa; shell"
                if change == "duplicate": data["controllers"] *= 2
                if change == "unknown_pc": data["controllers"][0]["computer"] = "missing"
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

    def test_observed_probe_spacing_retries_without_waiting_for_silence(self):
        attempts = Attempts(1)
        for now in (0, 3.4, 6.8, 10.2, 13.6):
            self.assertTrue(attempts.accept("controller", now))

    def test_duplicate_burst_does_not_postpone_next_eligible_packet(self):
        attempts = Attempts(1)
        self.assertTrue(attempts.accept("controller", 0))
        for now in (0.01, 0.1, 0.2, 0.4, 0.9):
            self.assertFalse(attempts.accept("controller", now))
        self.assertTrue(attempts.accept("controller", 1))

    def test_quick_controller_restart_is_not_hidden_by_old_twelve_second_window(self):
        attempts = Attempts(1)
        for now in (0, 3.4, 5):
            self.assertTrue(attempts.accept("a", now))
        self.assertTrue(attempts.accept("b", 5))

    def test_continuous_traffic_is_bounded_without_starvation(self):
        attempts = Attempts(1)
        # Integer millisecond ticks avoid an incidental floating-point boundary.
        accepted = [tick for tick in range(5000) if attempts.accept("a", tick / 1000)]
        self.assertEqual(accepted, [0, 1000, 2000, 3000, 4000])


class WakeTests(unittest.TestCase):
    def setUp(self):
        self.computer = Config.load(options()).computers["pc"]
        self.send = Mock()
        self.wake = Wake(sender=self.send)

    def test_every_attempt_sends_without_pc_state_or_cooldown(self):
        for _ in range(3):
            self.assertEqual(self.wake.attempt(self.computer), "wake_sent")
        self.assertEqual(self.send.call_count, 3)

    def test_legacy_availability_settings_are_ignored(self):
        data = options()
        data["computers"][0]["availability_entities"] = ["button.pc_online"]
        data["cooldown_seconds"] = 90
        computer = Config.load(data).computers["pc"]
        self.assertEqual(self.wake.attempt(computer), "wake_sent")
        self.assertFalse(hasattr(computer, "entities"))

    def test_regular_controller_probes_wake_again_without_long_cooldown(self):
        attempts = Attempts(1)
        for now in (0, 3.4, 6.8):
            self.assertTrue(attempts.accept("controller", now))
            self.assertEqual(self.wake.attempt(self.computer), "wake_sent")
        self.assertEqual(self.send.call_count, 3)

    def test_prepare_uninstall_cancels_pending_wake(self):
        self.assertEqual(self.wake.attempt(self.computer, cancelled=lambda: True), "cancelled")
        self.send.assert_not_called()

    def test_send_failure_is_reported_without_retries(self):
        self.send.side_effect = OSError("private detail")
        self.assertEqual(self.wake.attempt(self.computer), "send_failed")
        self.send.assert_called_once()

    def test_magic_packet_contains_ethernet_mac_not_controller_mac(self):
        with patch("xboxwake.wake.socket.socket") as factory:
            sock = factory.return_value.__enter__.return_value
            Wake.send(self.computer)
            packet, address = sock.sendto.call_args.args
            self.assertEqual(len(packet), 102)
            self.assertEqual(packet, b"\xff" * 6 + bytes.fromhex("107c611fc597") * 16)
            self.assertEqual(address, ("255.255.255.255", 9))


if __name__ == "__main__":
    unittest.main()
