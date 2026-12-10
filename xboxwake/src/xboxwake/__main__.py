"""One autonomous capture worker, timestamped stdout logs, no HA/MQTT clients."""
import json
import logging
import os
from pathlib import Path
import signal
import subprocess
import threading
import time
from . import __version__
from .config import Config
from .detection import Attempts, probe_source
from .radio import Capture, Radio, find_receiver
from .wake import Wake

LOG = logging.getLogger("xboxwake")


def configure_logging(level):
    # Supervisor supplies TZ. tzdata in the image makes local offsets and DST work.
    if hasattr(time, "tzset"):
        time.tzset()
    logging.basicConfig(level=level.upper(), format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%Y-%m-%dT%H:%M:%S%z", force=True)


def recover_radio(directory, channel):
    journal = directory / "radio-state.json"
    if journal.exists():
        previous = json.loads(journal.read_text(encoding="utf-8"))
        Radio(find_receiver(previous["mac"]), channel, directory).recover()
        LOG.info("Previous receiver state restored")


def run():
    directory = Path(os.environ.get("XBOXWAKE_DATA", "/data"))
    options = json.loads((directory / "options.json").read_text(encoding="utf-8"))
    config = Config.load(options)
    enabled = options.get("enabled", True)
    if not isinstance(enabled, bool):
        raise ValueError("Enabled must be true or false")
    configure_logging(config.log_level)
    LOG.info("XboxWake %s starting; timezone=%s; autonomous mode, no MQTT", __version__, os.environ.get("TZ", "UTC"))
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    controllers = {c.mac: c for c in config.controllers if c.enabled}
    attempts = Attempts(config.minimum_interval)
    wake = Wake()
    try:
        if not enabled or not controllers:
            try:
                recover_radio(directory, config.channel)
            except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError):
                LOG.error("Radio recovery incomplete. Reconnect the original receiver and restart before uninstalling.")
            LOG.info("Paused: enable XboxWake and add controllers in Configuration, then restart this add-on")
            stop.wait()
            return
        while not stop.is_set():
            try:
                interface = find_receiver(config.receiver_mac)
                with Radio(interface, config.channel, directory) as radio:
                    with Capture(radio.name, controllers) as capture:
                        LOG.info("Receiver ready on channel %s; %s controller(s); minimum WOL interval=%ss", config.channel, len(controllers), config.minimum_interval)
                        while not stop.is_set():
                            packet = capture.read()
                            if packet is None:
                                continue
                            address = probe_source(packet)
                            if address not in controllers or not attempts.accept(address, time.monotonic()):
                                continue
                            controller = controllers[address]
                            result = wake.attempt(config.computers[controller.computer], cancelled=stop.is_set)
                            LOG.info("%s → %s: %s", controller.name, controller.computer, result)
            except (OSError, RuntimeError, subprocess.SubprocessError):
                LOG.warning("Receiver unavailable or capture failed. Check dedicated adapter and channel; retry in 10 seconds.")
                stop.wait(10)
    finally:
        if (directory / "radio-state.json").exists():
            LOG.error("Radio recovery journal remains. Reconnect the original receiver and restart before uninstalling.")
        else:
            LOG.info("Stopped; no receiver recovery pending")


if __name__ == "__main__":
    try:
        run()
    except (ValueError, KeyError, TypeError, OSError):
        configure_logging("error")
        LOG.error("Invalid XboxWake configuration or private data. Check computers, controllers and the private receiver journal.")
        raise SystemExit(1)
