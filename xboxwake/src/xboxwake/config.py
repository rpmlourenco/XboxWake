"""Validated immutable runtime configuration. No shell interpolation."""
from dataclasses import dataclass
import ipaddress
import re

MAC = re.compile(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}")
ID = re.compile(r"[a-z0-9_]{1,32}")

def mac(value):
    value = str(value).lower()
    if not MAC.fullmatch(value) or int(value[:2], 16) & 1 or value == "00:00:00:00:00:00":
        raise ValueError("Use a unicast MAC address in aa:bb:cc:dd:ee:ff format")
    return value

@dataclass(frozen=True)
class Computer:
    id: str
    name: str
    mac: str
    broadcast: str
    port: int

@dataclass(frozen=True)
class Controller:
    name: str
    mac: str
    computer: str
    enabled: bool

@dataclass(frozen=True)
class Config:
    receiver_mac: str
    channel: int
    minimum_interval: int
    controllers: tuple[Controller, ...]
    computers: dict[str, Computer]
    log_level: str

    @classmethod
    def load(cls, data):
        receiver = data.get("receiver_mac", "auto")
        if receiver != "auto":
            receiver = mac(receiver)
        channel = data.get("channel", 165)
        minimum_interval = data.get("minimum_wol_interval_seconds", 1)
        for value, low, high in ((channel, 1, 196), (minimum_interval, 1, 5)):
            if type(value) is not int or not low <= value <= high:
                raise ValueError("Channel or timing outside supported limits")
        if len(data.get("controllers", [])) > 64 or len(data.get("computers", [])) > 32:
            raise ValueError("Maximum 64 controllers and 32 computers per receiver")
        computers = {}
        for item in data.get("computers", []):
            ident = item["id"]
            if not ID.fullmatch(ident) or ident in computers:
                raise ValueError("Computer IDs must be unique lowercase identifiers")
            broadcast = str(ipaddress.IPv4Address(item.get("broadcast", "255.255.255.255")))
            port = item.get("port", 9)
            if type(port) is not int or not 1 <= port <= 65535:
                raise ValueError("Invalid Wake-on-LAN port")
            name = item["name"]
            if not isinstance(name, str) or not 1 <= len(name) <= 80 or not name.isprintable():
                raise ValueError("Computer name must have 1–80 characters")
            computers[ident] = Computer(ident, name, mac(item["mac"]), broadcast, port)
        controllers, seen = [], set()
        for item in data.get("controllers", []):
            address = mac(item["mac"])
            if address in seen or item["computer"] not in computers:
                raise ValueError("Each controller needs a unique MAC and an existing computer")
            seen.add(address)
            if not isinstance(item["enabled"], bool):
                raise ValueError("Controller enabled must be true or false")
            if not isinstance(item["name"], str) or not 1 <= len(item["name"]) <= 80 or not item["name"].isprintable():
                raise ValueError("Controller name must have 1–80 characters")
            controllers.append(Controller(item["name"], address, item["computer"], item["enabled"]))
        level = data.get("log_level", "info")
        if level not in ("info", "warning", "error"):
            raise ValueError("Invalid log level")
        return cls(receiver, channel, minimum_interval, tuple(controllers), computers, level)
