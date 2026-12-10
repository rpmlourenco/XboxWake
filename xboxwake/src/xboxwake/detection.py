"""Small bounded parser and per-controller attempt tracking."""
import struct


def probe_source(packet):
    # Radiotap length is little endian; 802.11 management header is 24 bytes.
    if len(packet) < 8 or packet[0] != 0:
        return None
    offset = struct.unpack_from("<H", packet, 2)[0]
    if offset < 8 or len(packet) < offset + 24:
        return None
    fc = struct.unpack_from("<H", packet, offset)[0]
    if fc & 0x00ff != 0x0040:  # version 0, management / Probe Request
        return None
    return packet[offset + 10:offset + 16].hex(":")


class Attempts:
    def __init__(self, silence, cooldown):
        self.silence = silence
        self.cooldown = cooldown
        self.last_seen = {}
        self.last_attempt = {}

    def accept(self, address, now):
        previous = self.last_seen.get(address)
        self.last_seen[address] = now
        if previous is not None and now - previous < self.silence:
            return False
        last = self.last_attempt.get(address)
        if last is not None and now - last < self.cooldown:
            return False
        self.last_attempt[address] = now
        return True
