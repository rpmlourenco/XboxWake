"""MQTT Discovery, bounded outbound traffic and explicit lifecycle cleanup."""
import json
from pathlib import Path
import threading
import time
import uuid
from collections import deque
from paho.mqtt import client as mqtt
from . import __version__


def atomic_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value), encoding="utf-8")
    temporary.replace(path)


class Discovery:
    def __init__(self, ident, controllers):
        self.base = "xboxwake/" + ident
        self.ident = ident
        self.controllers = controllers

    def configs(self):
        device = {"identifiers": ["xboxwake_" + self.ident], "name": "XboxWake",
                  "manufacturer": "XboxWake", "model": "Passive Xbox Wireless receiver",
                  "sw_version": __version__}
        common = {"device": device, "availability_topic": self.base + "/bridge"}
        configs = {}
        for controller in self.controllers:
            key = controller.mac.replace(":", "")
            uid = self.ident + "_" + key
            shared = dict(common, unique_id=uid + "_attempt", name=controller.name + " · Wake attempt",
                          state_topic=self.base + "/" + key + "/event", event_types=["wake_attempt"],
                          icon="mdi:microsoft-xbox-controller")
            configs["homeassistant/event/xboxwake_" + uid + "/config"] = shared
            sensor = dict(common, unique_id=uid + "_result", name=controller.name + " · Last result",
                          state_topic=self.base + "/" + key + "/state",
                          value_template="{{ value_json.result }}", json_attributes_topic=self.base + "/" + key + "/state",
                          entity_category="diagnostic", icon="mdi:power")
            configs["homeassistant/sensor/xboxwake_" + uid + "/config"] = sensor
        configs["homeassistant/button/xboxwake_" + self.ident + "_cleanup/config"] = dict(
            common, unique_id=self.ident + "_cleanup", name="Prepare uninstall",
            command_topic=self.base + "/prepare_uninstall", payload_press="PREPARE_UNINSTALL",
            entity_category="config", icon="mdi:package-variant-remove")
        configs["homeassistant/binary_sensor/xboxwake_" + self.ident + "_receiver/config"] = dict(
            common, unique_id=self.ident + "_receiver", name="Receiver",
            state_topic=self.base + "/availability", payload_on="online", payload_off="offline",
            device_class="connectivity", entity_category="diagnostic")
        return configs

    def topics(self):
        topics = set(self.configs()) | {self.base + "/availability", self.base + "/bridge", self.base + "/prepare_uninstall"}
        for controller in self.controllers:
            key = controller.mac.replace(":", "")
            topics.update((self.base + "/" + key + "/event", self.base + "/" + key + "/state"))
        return topics


class Bridge:
    def __init__(self, supervisor, controllers, directory, prepare_event, advertise=True):
        self.supervisor = supervisor
        self.pending = deque()
        self.directory = Path(directory)
        id_file = self.directory / "installation.json"
        if id_file.exists():
            ident = json.loads(id_file.read_text(encoding="utf-8"))["id"]
        else:
            ident = uuid.uuid4().hex[:16]
            atomic_json(id_file, {"id": ident})
        self.discovery = Discovery(ident, controllers)
        self.manifest = self.directory / "mqtt-topics.json"
        old = set(json.loads(self.manifest.read_text(encoding="utf-8"))) if self.manifest.exists() else set()
        self.topics = old | self.discovery.topics()
        # Persist only when configuration changes, never per packet.
        if self.topics != old:
            atomic_json(self.manifest, sorted(self.topics))
        self.stale = old - self.discovery.topics()
        self.prepare_event = prepare_event
        self.advertise = advertise
        self.connected = threading.Event()
        self.receiver_ready = False
        self.lock = threading.RLock()
        self.last_birth = 0.0
        settings = supervisor.get("/services/mqtt")["data"]
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="xboxwake_" + ident,
                                  clean_session=True, reconnect_on_failure=True)
        self.client.username_pw_set(settings["username"], settings["password"])
        if settings.get("ssl"):
            self.client.tls_set()
        self.client.max_queued_messages_set(32)
        self.client.max_inflight_messages_set(8)
        self.client.reconnect_delay_set(min_delay=2, max_delay=60)
        self.client.will_set(self.discovery.base + "/bridge", "offline", qos=1, retain=True)
        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect
        self.client.on_message = self.on_message
        self.client.connect_async(settings["host"], int(settings["port"]), keepalive=60)
        self.client.loop_start()

    def publish(self, topic, value, retain=False, qos=0):
        # Never queue old wake events over a broker outage.
        if not self.connected.is_set():
            return None
        if isinstance(value, dict):
            value = json.dumps(value, separators=(",", ":"), ensure_ascii=False)
        info = self.client.publish(topic, value, retain=retain, qos=qos)
        return info if info.rc == mqtt.MQTT_ERR_SUCCESS else None

    def on_connect(self, client, userdata, flags, reason, properties):
        if reason.is_failure:
            return
        with self.lock:
            self.connected.set()
            client.subscribe([(self.discovery.base + "/prepare_uninstall", 0), ("homeassistant/status", 0)])
            if self.advertise:
                self.announce()

    def on_disconnect(self, client, userdata, flags, reason, properties):
        with self.lock:
            self.connected.clear()

    def announce(self):
        self.pending = deque([(topic, "") for topic in self.stale])
        self.pending.extend(self.discovery.configs().items())
        self.publish(self.discovery.base + "/bridge", "online", retain=True, qos=1)
        self.availability(self.receiver_ready)

    def service(self):
        # Called by the capture worker, never block the MQTT callback/PUBACK loop.
        with self.lock:
            if not self.advertise:
                self.pending.clear()
                return
            for _ in range(4):
                if not self.pending:
                    break
                topic, payload = self.pending[0]
                if self.publish(topic, payload, retain=True, qos=1) is None:
                    break
                self.pending.popleft()

    def on_message(self, client, userdata, message):
        with self.lock:
            if message.topic == self.discovery.base + "/prepare_uninstall":
                if not message.retain and message.payload == b"PREPARE_UNINSTALL":
                    # Stop all new discovery publications immediately; main loop cleans up.
                    self.advertise = False
                    self.prepare_event.set()
            elif self.advertise and message.payload == b"online" and time.monotonic() - self.last_birth > 10:
                self.last_birth = time.monotonic()
                self.announce()

    def availability(self, ready):
        with self.lock:
            self.receiver_ready = ready
            if self.advertise:
                self.publish(self.discovery.base + "/availability", "online" if ready else "offline", retain=True, qos=1)

    def report(self, controller, result):
        with self.lock:
            if not self.advertise:
                return
            key = controller.mac.replace(":", "")
            event = {"event_type": "wake_attempt", "computer": controller.computer, "result": result,
                     "timestamp": time.time()}
            self.publish(self.discovery.base + "/" + key + "/event", event)
            self.publish(self.discovery.base + "/" + key + "/state", event, retain=True)

    def cleanup(self, timeout=8):
        with self.lock:
            self.advertise = False
        if not self.connected.wait(timeout):
            return False
        try:
            if self.supervisor.get("/core/api/config").get("state") != "RUNNING":
                return False
        except (OSError, ValueError, KeyError, TypeError):
            return False
        deadline = time.monotonic() + timeout
        for topic in sorted(self.topics):
            with self.lock:
                info = self.publish(topic, "", retain=True, qos=1)
            if info is None:
                return False
            try:
                info.wait_for_publish(timeout=max(0.01, deadline - time.monotonic()))
                if not info.is_published():
                    return False
            except (RuntimeError, ValueError):
                return False
            if time.monotonic() > deadline:
                return False
        return True

    def close(self):
        self.client.disconnect()
        self.client.loop_stop()
