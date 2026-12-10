"""Exercise the real entry point without MQTT, tokens, HA or a radio."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime


class StandaloneRuntimeTests(unittest.TestCase):
    def test_runs_without_supervisor_token_and_stops_cleanly_with_timestamped_logs(self):
        with tempfile.TemporaryDirectory() as path:
            Path(path, "options.json").write_text(json.dumps({}), encoding="utf-8")
            env = dict(os.environ, XBOXWAKE_DATA=path, PYTHONUNBUFFERED="1", TZ="Europe/Madrid")
            env.pop("SUPERVISOR_TOKEN", None)
            process = subprocess.Popen([sys.executable, "-m", "xboxwake"], stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, text=True, encoding="utf-8", env=env)
            try:
                first = process.stdout.readline()
                lines = [first]
                for _ in range(4):
                    line = process.stdout.readline()
                    lines.append(line)
                    if "Paused:" in line or not line:
                        break
                self.assertIn("autonomous mode, no MQTT", first)
                self.assertTrue(any("Paused:" in line for line in lines))
                prefix = first.split(" ", 1)[0]
                parsed = datetime.strptime(prefix, "%Y-%m-%dT%H:%M:%S%z")
                self.assertIsNotNone(parsed.utcoffset())
                process.terminate()
                output, _ = process.communicate(timeout=5)
                self.assertEqual(process.returncode, 0)
                self.assertIn("Stopped; no receiver recovery pending", output)
                for line in ("".join(lines) + output).splitlines():
                    self.assertRegex(line, r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{4} ")
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()
