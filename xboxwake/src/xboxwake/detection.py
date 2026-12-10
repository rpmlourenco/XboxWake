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
    """Bound bursts without requiring the controller to stop transmitting."""
    def __init__(self, minimum_interval):
        self.minimum_interval = minimum_interval
        self.last_accepted = {}

    def accept(self, address, now):
        previous = self.last_accepted.get(address)
        if previous is not None and now - previous < self.minimum_interval:
            return False
        self.last_accepted[address] = now
        return True
