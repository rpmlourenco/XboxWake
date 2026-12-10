"""Read-only HA checks followed by a local UDP Magic Packet, never HA services."""
import json
import socket
import time
from urllib.request import Request, urlopen


class Supervisor:
    def __init__(self, token, base="http://supervisor"):
        self.token = token
        self.base = base.rstrip("/")

    def get(self, path):
        request = Request(self.base + path, headers={"Authorization": "Bearer " + self.token})
        with urlopen(request, timeout=3) as response:
            return json.load(response)


class Wake:
    def __init__(self, supervisor, sender=None, clock=time.monotonic):
        self.supervisor = supervisor
        self.sender = sender or self.send
        self.clock = clock
        self.last_sent = {}

    @staticmethod
    def send(computer):
        packet = b"\xff" * 6 + bytes.fromhex(computer.mac.replace(":", "")) * 16
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.sendto(packet, (computer.broadcast, computer.port))

    def attempt(self, computer, cooldown, cancelled=lambda: False):
        now = self.clock()
        if now - self.last_sent.get(computer.id, float("-inf")) < cooldown:
            return "cooldown"
        try:
            # Refuse to infer PC state while HA itself is starting or unreachable.
            if self.supervisor.get("/core/api/config").get("state") != "RUNNING":
                return "ha_not_ready"
            for entity in computer.entities:
                state = self.supervisor.get("/core/api/states/" + entity)
                if state.get("entity_id") != entity:
                    return "status_unknown"
                if state.get("state") != "unavailable":
                    # Even unknown is conservatively blocked; missing is never offline.
                    return "pc_available"
            if cancelled():
                return "cancelled"
            self.sender(computer)
        except (OSError, ValueError, KeyError, TypeError):
            return "check_or_send_failed"
        self.last_sent[computer.id] = now
        return "wake_sent"
