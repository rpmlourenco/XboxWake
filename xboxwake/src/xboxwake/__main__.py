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
from .options import SupervisorOptions, StoreError
from .runtime import Runtime
from .web import ApplicationServer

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


def start_interface(runtime, store, stop):
    holder = []
    def serve():
        while not stop.is_set():
            try:
                port = store.port()
                if stop.is_set():
                    return
                server = ApplicationServer(("0.0.0.0", port), runtime)
                holder.append(server)
                LOG.info("Web interface ready through Home Assistant ingress")
                server.serve_forever(poll_interval=1)
                return
            except (StoreError, OSError, ValueError, KeyError):
                LOG.warning("Web interface unavailable; wake remains active. Retry in 30 seconds.")
                stop.wait(30)
    thread = threading.Thread(target=serve, name="xboxwake-interface", daemon=True)
    thread.start()
    return holder, thread


def run():
    directory = Path(os.environ.get("XBOXWAKE_DATA", "/data"))
    options = json.loads((directory / "options.json").read_text(encoding="utf-8"))
    config = Config.load(options)
    if not isinstance(options.get("enabled", True), bool):
        raise ValueError("Enabled must be true or false")
    configure_logging(config.log_level)
    LOG.info("XboxWake %s starting; timezone=%s; autonomous mode, no MQTT", __version__, os.environ.get("TZ", "UTC"))
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    token = os.environ.get("SUPERVISOR_TOKEN")
    store = SupervisorOptions(token) if token else None
    runtime = Runtime(options, store)
    holder, interface_thread = start_interface(runtime, store, stop) if store else ([], None)
    if not store:
        LOG.info("No Supervisor session; web interface disabled, wake available")
    wake = Wake()
    attempts, interval = Attempts(config.minimum_interval), config.minimum_interval
    paused_logged = False
    try:
        while not stop.is_set():
            config, enabled, controllers, discovering = runtime.capture_plan()
            if not enabled or (not controllers and not discovering):
                if not paused_logged:
                    try:
                        recover_radio(directory, config.channel)
                    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError):
                        LOG.error("Radio recovery incomplete. Reconnect the original receiver and restart before uninstalling.")
                    LOG.info("Paused: enable XboxWake or add a controller through the web interface")
                    paused_logged = True
                runtime.changed.wait(1)
                runtime.changed.clear()
                continue
            paused_logged = False
            radio_key = (config.receiver_mac, config.channel)
            try:
                interface = find_receiver(config.receiver_mac)
                with Radio(interface, config.channel, directory) as radio:
                    addresses = None if discovering else tuple(sorted(controllers))
                    with Capture(radio.name, addresses) as capture:
                        runtime.set_radio(True)
                        LOG.info("Receiver ready on channel %s; %s controller(s); minimum WOL interval=%ss", config.channel, len(controllers), config.minimum_interval)
                        filter_key = addresses
                        controller_keys = tuple(sorted(controllers))
                        while not stop.is_set():
                            config, enabled, controllers, discovering = runtime.capture_plan()
                            if not enabled or (not controllers and not discovering) or radio_key != (config.receiver_mac, config.channel):
                                break
                            addresses = None if discovering else tuple(sorted(controllers))
                            if addresses != filter_key:
                                capture.set_addresses(addresses)
                                filter_key = addresses
                            if interval != config.minimum_interval:
                                interval = config.minimum_interval
                                attempts = Attempts(interval)
                            # Keep transient rate-limit state bounded when controllers are removed.
                            current_keys = tuple(sorted(controllers))
                            if current_keys != controller_keys:
                                attempts.last_accepted = {key: value for key, value in attempts.last_accepted.items() if key in controllers}
                                controller_keys = current_keys
                            packet = capture.read()
                            if packet is None:
                                continue
                            runtime.observe(packet)
                            config, enabled, controllers, _ = runtime.capture_plan()
                            if not enabled or radio_key != (config.receiver_mac, config.channel):
                                continue
                            address = probe_source(packet)
                            if address not in controllers or not attempts.accept(address, time.monotonic()):
                                continue
                            controller = controllers[address]
                            result = wake.attempt(config.computers[controller.computer], cancelled=stop.is_set)
                            LOG.info("%s → %s: %s", controller.name, controller.computer, result)
                            runtime.record(controller.name + " → " + config.computers[controller.computer].name, address, result)
                runtime.set_radio(False)
            except (OSError, RuntimeError, subprocess.SubprocessError):
                runtime.set_radio(False, "Não foi possível usar o recetor. Confirma a ligação USB e o canal.")
                LOG.warning("Receiver unavailable or capture failed. Check dedicated adapter and channel; retry in 10 seconds.")
                runtime.changed.wait(10)
                runtime.changed.clear()
    finally:
        stop.set()
        if holder:
            holder[0].shutdown()
            holder[0].server_close()
        if interface_thread:
            interface_thread.join(timeout=5)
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
