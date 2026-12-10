"""Unconditional local UDP Wake-on-LAN; no HA API or MQTT dependencies."""
import socket


class Wake:
    def __init__(self, sender=None):
        self.sender = sender or self.send

    @staticmethod
    def send(computer):
        packet = b"\xff" * 6 + bytes.fromhex(computer.mac.replace(":", "")) * 16
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.sendto(packet, (computer.broadcast, computer.port))

    def attempt(self, computer, cancelled=lambda: False):
        # Uninstall/stop still cancels work; PC availability never blocks a wake.
        if cancelled():
            return "cancelled"
        try:
            self.sender(computer)
        except OSError:
            return "send_failed"
        return "wake_sent"
