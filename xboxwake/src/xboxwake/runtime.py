"""Shared, bounded UI state. Capture never waits for a configuration HTTP write."""
from collections import deque
from copy import deepcopy
import logging
import re
import threading
import time
import unicodedata
from . import __version__
from .config import Config, mac
from .discovery import Discovery


class Runtime:
    def __init__(self, options, store=None, clock=time.monotonic, preview=False):
        self.lock = threading.RLock()
        self.changed = threading.Event()
        self.options = deepcopy(options)
        self.config = Config.load(options)
        self.store = store
        self.discovery = Discovery(clock)
        self.ready = False
        self.radio_error = None
        self.events = deque(maxlen=32)
        self.last_seen = {}
        self.preview = preview

    def snapshot(self):
        with self.lock:
            names = {c.mac: c.name for c in self.config.controllers}
            return {"version": __version__, "preview": self.preview, "enabled": self.options.get("enabled", True),
                    "receiver": {"ready": self.ready, "channel": self.config.channel, "error": self.radio_error},
                    "options": deepcopy(self.options), "discovery": self.discovery.snapshot(names),
                    "events": list(self.events), "last_seen": dict(self.last_seen)}

    def capture_plan(self):
        with self.lock:
            active = self.discovery.active
            controllers = {c.mac: c for c in self.config.controllers if c.enabled}
            return self.config, self.options.get("enabled", True), controllers, active

    def observe(self, packet):
        with self.lock:
            self.discovery.observe(packet)

    def set_radio(self, ready, error=None):
        with self.lock:
            self.ready = ready
            self.radio_error = error

    def record(self, message, address=None, result=None):
        with self.lock:
            self.events.appendleft({"time": time.time(), "message": message, "result": result})
            if address:
                self.last_seen[address] = time.time()

    def mutate(self, change):
        if self.store is None:
            raise ValueError("A configuração só pode ser guardada através do Supervisor.")
        # No capture-state lock during a Supervisor round trip (up to 3 seconds).
        options = self.store.update(change)
        config = Config.load(options)
        with self.lock:
            old_radio = (self.config.receiver_mac, self.config.channel)
            self.options = deepcopy(options)
            self.config = config
            allowed = {c.mac for c in config.controllers}
            self.last_seen = {key: value for key, value in self.last_seen.items() if key in allowed}
            if old_radio != (config.receiver_mac, config.channel) or not options.get("enabled", True):
                self.discovery.cancel()
            self.changed.set()
        logging.getLogger().setLevel(config.log_level.upper())

    def action(self, route, body):
        if route == "discovery/start":
            with self.lock:
                if not self.options.get("enabled", True):
                    raise ValueError("Ativa o XboxWake antes de procurar comandos.")
                if body.get("computer") not in self.config.computers:
                    raise ValueError("Adiciona ou seleciona primeiro um computador.")
                self.discovery.begin(body["computer"])
                self.changed.set()
        elif route == "discovery/select":
            with self.lock:
                self.discovery.choose(body.get("session"), body.get("candidate"), {c.mac for c in self.config.controllers})
                self.changed.set()
        elif route == "discovery/off":
            with self.lock:
                self.discovery.confirm_off(body.get("session"))
                self.changed.set()
        elif route == "discovery/cancel":
            with self.lock:
                self.discovery.cancel()
                self.changed.set()
        elif route == "controllers/add":
            with self.lock:
                address = self.discovery.verified_address(body.get("session"))
                target = self.discovery.target
            def add(options):
                if any(c["mac"].lower() == address for c in options.get("controllers", [])):
                    raise ValueError("Este comando já está adicionado.")
                options.setdefault("controllers", []).append({"name": body.get("name", ""), "mac": address,
                                                              "computer": target, "enabled": True})
            self.mutate(add)
            with self.lock:
                self.discovery.cancel()
            self.record("Comando adicionado")
            logging.info("Controller added through confirmed discovery")
        elif route in ("controllers/update", "controllers/delete"):
            address = mac(body.get("address", ""))
            def change(options):
                item = next((c for c in options.get("controllers", []) if c["mac"].lower() == address), None)
                if item is None:
                    raise ValueError("Este comando já não está na configuração.")
                if route.endswith("delete"):
                    options["controllers"].remove(item)
                else:
                    for key in ("name", "computer", "enabled"):
                        if key in body:
                            item[key] = body[key]
            self.mutate(change)
            self.record("Comando atualizado" if route.endswith("update") else "Comando removido")
        elif route in ("computers/save", "computers/delete"):
            def change(options):
                computers = options.setdefault("computers", [])
                ident = body.get("id")
                item = next((c for c in computers if c["id"] == ident), None) if ident else None
                if route.endswith("delete"):
                    if item is None:
                        raise ValueError("Este computador já não está na configuração.")
                    if any(c["computer"] == ident for c in options.get("controllers", [])):
                        raise ValueError("Muda ou remove primeiro os comandos associados a este computador.")
                    computers.remove(item)
                    return
                if ident and item is None:
                    raise ValueError("Este computador já não está na configuração.")
                if item is None:
                    normalized = unicodedata.normalize("NFKD", str(body.get("name", ""))).encode("ascii", "ignore").decode()
                    base = re.sub(r"[^a-z0-9]+", "_", normalized.lower()).strip("_")[:24] or "pc"
                    ident, number = base, 2
                    while any(c["id"] == ident for c in computers):
                        ident = base + "_" + str(number)
                        number += 1
                    item = {"id": ident}
                    computers.append(item)
                item.update({"name": body.get("name", ""), "mac": body.get("mac", ""),
                             "broadcast": body.get("broadcast", "255.255.255.255"), "port": body.get("port", 9)})
            self.mutate(change)
            self.record("Computadores atualizados")
        elif route == "settings":
            allowed = {"enabled", "receiver_mac", "channel", "minimum_wol_interval_seconds", "log_level"}
            if not set(body) <= allowed:
                raise ValueError("Definição desconhecida.")
            if "enabled" in body and not isinstance(body["enabled"], bool):
                raise ValueError("Estado inválido.")
            self.mutate(lambda options: options.update(body))
            self.record("Definições atualizadas")
        else:
            raise ValueError("Ação desconhecida.")
        return self.snapshot()
