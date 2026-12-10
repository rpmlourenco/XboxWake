"""Bounded, opt-in discovery with a user-confirmed power cycle. No packet storage."""
import secrets
import time
from .config import mac
from .detection import probe_source
import struct


def discovery_probe(packet):
    source = probe_source(packet)
    if source is None:
        return None
    try:
        mac(source)
    except ValueError:
        return None
    offset = struct.unpack_from("<H", packet, 2)[0]
    end = len(packet)
    # Radiotap flags are after the presence words and optional aligned TSFT field.
    present = struct.unpack_from("<I", packet, 4)[0]
    position, word = 8, present
    while word & (1 << 31):
        if position + 4 > offset:
            return None
        word = struct.unpack_from("<I", packet, position)[0]
        position += 4
    if present & 1:
        position = (position + 7) & ~7
        position += 8
    if present & 2:
        if position >= offset:
            return None
        if packet[position] & 0x10:  # Frame includes an FCS trailer.
            end -= 4
    position = offset + 24
    empty_ssid = False
    while position + 2 <= end:
        kind, length = packet[position:position + 2]
        position += 2
        if position + length > end:
            return None
        if kind == 0:
            if length:
                return None
            empty_ssid = True
        position += length
    if not empty_ssid or position != end:
        return None
    sequence = struct.unpack_from("<H", packet, offset + 22)[0]
    return source, sequence


class Discovery:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.cancel()

    def cancel(self):
        self.id = None
        self.phase = "idle"
        self.target = None
        self.candidates = {}
        self.baseline = set()
        self.selected = None
        self.error = None
        self.started = self.deadline = self.phase_deadline = 0
        self.last_matching = 0

    def begin(self, computer):
        self.cancel()
        self.id = secrets.token_hex(16)
        self.target = computer
        self.phase = "baseline"
        self.started = self.clock()
        self.deadline = self.started + 120
        self.phase_deadline = self.started + 3
        return self.id

    def tick(self):
        now = self.clock()
        if self.phase == "idle":
            return
        if now >= self.deadline:
            self.phase = "expired"
            return
        if self.phase == "baseline" and now >= self.phase_deadline:
            self.phase = "listening"
            self.phase_deadline = now + 42
        elif self.phase == "listening" and now >= self.phase_deadline:
            self.phase = "found" if self.candidates else "empty"
        elif self.phase == "quiet":
            if now - self.last_matching >= 5:
                self.phase = "await_on"
                self.phase_deadline = now + 30
            elif now >= self.phase_deadline:
                self.phase = "await_off"
                self.error = "Ainda recebemos sinal. Desliga o comando e tenta confirmar novamente."
        elif self.phase == "await_on" and now >= self.phase_deadline:
            self.phase = "await_off"
            self.error = "Não recebemos a segunda ligação. Desliga e volta a confirmar."

    @property
    def active(self):
        self.tick()
        return self.phase in ("baseline", "listening", "quiet", "await_on")

    def observe(self, packet):
        self.tick()
        if not self.active:
            return
        result = discovery_probe(packet)
        if result is None:
            return
        address, sequence = result
        now = self.clock()
        if self.phase == "baseline":
            if len(self.baseline) < 64:
                self.baseline.add(address)
        elif self.phase == "listening":
            if address in self.baseline:
                return
            if address not in self.candidates:
                if len(self.candidates) >= 16:
                    return
                self.candidates[address] = {"id": secrets.token_hex(8), "address": address,
                                            "count": 0, "last": -1000, "sequence": None}
            candidate = self.candidates[address]
            if candidate["sequence"] != sequence or now - candidate["last"] >= 0.25:
                candidate["count"] += 1
                candidate["sequence"] = sequence
            candidate["last"] = now
        elif self.selected and address == self.selected:
            if self.phase == "quiet":
                self.last_matching = now
            elif self.phase == "await_on":
                self.phase = "verified"
                self.error = None

    def require_session(self, session):
        self.tick()
        if not self.id or session != self.id or self.phase in ("idle", "expired"):
            raise ValueError("A descoberta terminou. Começa novamente.")

    def choose(self, session, candidate_id, registered):
        self.require_session(session)
        if self.phase not in ("listening", "found"):
            raise ValueError("Começa uma nova procura para selecionar outro comando.")
        selected = next((v for v in self.candidates.values() if v["id"] == candidate_id), None)
        if selected is None:
            raise ValueError("Seleciona um sinal encontrado nesta procura.")
        if selected["address"] in registered:
            raise ValueError("Este comando já está adicionado.")
        self.selected = selected["address"]
        self.phase = "await_off"
        self.error = None

    def confirm_off(self, session):
        self.require_session(session)
        if self.phase != "await_off":
            raise ValueError("Seleciona primeiro o comando a confirmar.")
        self.phase = "quiet"
        self.error = None
        self.last_matching = self.clock()
        self.phase_deadline = self.clock() + 25

    def verified_address(self, session):
        self.require_session(session)
        if self.phase != "verified" or not self.selected:
            raise ValueError("Confirma o comando desligando-o e voltando a ligá-lo antes de guardar.")
        return self.selected

    def snapshot(self, registered):
        self.tick()
        now = self.clock()
        candidates = []
        for candidate in self.candidates.values():
            address = candidate["address"]
            candidates.append({"id": candidate["id"], "address": address, "count": candidate["count"],
                               "last_seen_seconds": round(max(0, now - candidate["last"])),
                               "registered_name": registered.get(address)})
        return {"id": self.id, "phase": self.phase, "computer": self.target,
                "remaining": max(0, round(min(self.deadline, self.phase_deadline) - now)) if self.active else 0,
                "candidates": candidates, "selected": self.selected, "error": self.error}
