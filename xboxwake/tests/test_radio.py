import json
import tempfile
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
from xboxwake.radio import Radio


class RadioTests(unittest.TestCase):
    @patch("xboxwake.radio.command")
    def test_normal_stop_restores_original_interface_and_removes_monitor(self, command):
        command.side_effect = ["type managed", json.dumps([{"flags": ["UP"]}]), "Not connected.", "", "", "", "", "channel 165", "", ""]
        with Radio("dedicated", 165):
            pass
        calls = [call.args for call in command.call_args_list]
        self.assertIn(("iw", "dev", "xboxwake0", "del"), calls)
        self.assertEqual(calls[-1], ("ip", "link", "set", "dev", "dedicated", "up"))

    @patch("xboxwake.radio.command")
    def test_channel_failure_still_restores_original_interface(self, command):
        command.side_effect = ["type managed", json.dumps([{"flags": []}]), "Not connected.", "", "", "", subprocess.CalledProcessError(1, "iw"), "", ""]
        with self.assertRaises(subprocess.CalledProcessError):
            with Radio("dedicated", 165):
                pass
        self.assertEqual(command.call_args.args, ("ip", "link", "set", "dev", "dedicated", "down"))

    @patch("xboxwake.radio.command")
    def test_connected_wifi_is_never_taken_over(self, command):
        command.side_effect = ["type managed", json.dumps([{"flags": ["UP"]}]), "Connected to access point"]
        with self.assertRaises(RuntimeError):
            with Radio("dedicated", 165):
                pass
        self.assertEqual(command.call_count, 3)


@unittest.skipIf(os.name == "nt", "Linux sysfs recovery test")
class RecoveryTests(unittest.TestCase):
    @patch("xboxwake.radio.command")
    def test_interrupted_run_restores_only_owned_radio(self, command):
        with tempfile.TemporaryDirectory() as path:
            base = Path(path)
            net = base / "net"
            for name in ("receiver", "xboxwake0"):
                (net / name).mkdir(parents=True)
                (net / name / "phy80211").symlink_to(base / "phy1", target_is_directory=True)
            (net / "receiver" / "address").write_text("6c:5d:3a:1f:7f:b6")
            (base / "radio-state.json").write_text(json.dumps({"mac": "6c:5d:3a:1f:7f:b6", "was_up": True}))
            with patch("xboxwake.radio.NET", net):
                Radio("receiver", 165, base).recover()
            self.assertFalse((base / "radio-state.json").exists())
            self.assertEqual(command.call_args_list[0].args, ("iw", "dev", "xboxwake0", "del"))
            self.assertEqual(command.call_args.args, ("ip", "link", "set", "dev", "receiver", "up"))

    @patch("xboxwake.radio.command")
    def test_another_receiver_cannot_consume_recovery_journal(self, command):
        with tempfile.TemporaryDirectory() as path:
            base = Path(path)
            (base / "net" / "receiver").mkdir(parents=True)
            (base / "net" / "receiver" / "address").write_text("6c:5d:3a:00:00:01")
            journal = base / "radio-state.json"
            journal.write_text(json.dumps({"mac": "6c:5d:3a:1f:7f:b6", "was_up": True}))
            with patch("xboxwake.radio.NET", base / "net"):
                with self.assertRaises(RuntimeError):
                    Radio("receiver", 165, base).recover()
            self.assertTrue(journal.exists())
            command.assert_not_called()
