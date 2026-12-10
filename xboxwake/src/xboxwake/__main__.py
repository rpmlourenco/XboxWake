"""Single capture worker; no web server, polling of PC state or traffic files."""
import json
import logging
import os
from pathlib import Path
import signal
import subprocess
import threading
import time
from .config import Config
from .detection import Attempts, probe_source
from .mqtt import Bridge
from .radio import Capture, Radio, find_receiver
from .wake import Supervisor, Wake

LOG = logging.getLogger("xboxwake")


def run():
    directory = Path(os.environ.get("XBOXWAKE_DATA", "/data"))
    options = json.loads((directory / "options.json").read_text(encoding="utf-8"))
    config = Config.load(options)
    enabled = options.get("enabled", True)
    if not isinstance(enabled, bool):
        raise ValueError("Enabled must be true or false")
    logging.basicConfig(level=config.log_level.upper(), format="%(levelname)s %(message)s")
    stop, prepare = threading.Event(), threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    prepared_file = directory / "uninstall-ready"
    if not enabled:
        prepared_file.unlink(missing_ok=True)
    paused = not enabled or prepared_file.exists()
    supervisor = Supervisor(os.environ["SUPERVISOR_TOKEN"])
    bridge = None
    try:
        while bridge is None and not stop.is_set():
            try:
                bridge = Bridge(supervisor, config.controllers, directory, prepare, advertise=not paused)
            except (OSError, ValueError, KeyError, TypeError):
                LOG.warning("MQTT service discovery unavailable; retry in 15 seconds")
                stop.wait(15)
        if bridge is None:
            return
        if paused:
            if (directory / "radio-state.json").exists():
                try:
                    old = json.loads((directory / "radio-state.json").read_text(encoding="utf-8"))
                    Radio(find_receiver(old["mac"]), config.channel, directory).recover()
                except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError):
                    LOG.error("Radio recovery incomplete. Reconnect the original receiver and restart before uninstalling.")
            if not bridge.cleanup():
                LOG.error("MQTT cleanup incomplete. Restore the broker and restart before uninstalling.")
            LOG.info("XboxWake paused. To rearm after preparing uninstall, save enabled=false, start, then save enabled=true and restart.")
            stop.wait()
            return
        controllers = {c.mac: c for c in config.controllers if c.enabled}
        attempts = Attempts(config.silence, config.cooldown)
        wake = Wake(supervisor)
        if not controllers:
            LOG.info("No enabled controllers. Add computers and controllers in the Configuration tab, then restart this add-on.")
            while not stop.wait(1) and not prepare.is_set():
                bridge.service()
        while controllers and not stop.is_set() and not prepare.is_set():
            try:
                interface = find_receiver(config.receiver_mac)
                with Radio(interface, config.channel, directory) as radio:
                    with Capture(radio.name, controllers) as capture:
                        bridge.availability(True)
                        LOG.info("Receiver ready on channel %s; %s controller(s)", config.channel, len(controllers))
                        while not stop.is_set() and not prepare.is_set():
                            bridge.service()
                            packet = capture.read()
                            if packet is None:
                                continue
                            address = probe_source(packet)
                            if address not in controllers or not attempts.accept(address, time.monotonic()):
                                continue
                            controller = controllers[address]
                            if stop.is_set() or prepare.is_set():
                                break
                            result = wake.attempt(config.computers[controller.computer], config.cooldown,
                                                  cancelled=lambda: stop.is_set() or prepare.is_set())
                            bridge.report(controller, result)
                            LOG.info("%s → %s: %s", controller.name, controller.computer, result)
            except (OSError, RuntimeError, subprocess.SubprocessError):
                bridge.availability(False)
                LOG.warning("Receiver unavailable or capture failed. Check dedicated adapter and channel; retry in 10 seconds.")
                stop.wait(10)
        if prepare.is_set():
            prepared_file.write_text("Wake disabled; MQTT cleanup requested.\n", encoding="utf-8")
            LOG.info("Wake disabled. Preparing uninstall.")
    finally:
        if bridge is not None:
            if bridge.cleanup():
                LOG.info("MQTT cleanup confirmed. Discovery and retained telemetry removed.")
            else:
                LOG.error("MQTT cleanup incomplete. Do not uninstall yet: restore the broker, restart and stop XboxWake again.")
            bridge.close()


if __name__ == "__main__":
    try:
        run()
    except (ValueError, KeyError, TypeError):
        logging.error("Invalid XboxWake configuration. Check computers, controllers and availability entity IDs.")
        raise SystemExit(1)
