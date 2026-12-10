"""Discover only the dedicated Xbox receiver and restore it on every normal exit."""
import ctypes as C
import ctypes.util
from pathlib import Path
import re
import json
import subprocess
import select

NET = Path("/sys/class/net")


def command(*args):
    result = subprocess.run(args, check=True, capture_output=True, text=True, timeout=5)
    return result.stdout


def find_receiver(expected="auto", root=Path("/sys/class/net")):
    matches = []
    for interface in root.iterdir():
        try:
            if (interface / "type").read_text().strip() != "1":
                continue
            device = (interface / "device").resolve()
            usb = next((p for p in (device, *device.parents) if (p / "idVendor").exists()), None)
            if usb is None:
                continue
            if (usb / "idVendor").read_text().strip() != "045e" or (usb / "idProduct").read_text().strip() != "02fe":
                continue
            if (device / "driver").resolve().name != "mt76x2u":
                continue
            address = (interface / "address").read_text().strip().lower()
            # ARPHRD_ETHER above excludes a virtual radiotap monitor on this USB radio.
            if expected == "auto" or address == expected:
                matches.append(interface.name)
        except (OSError, StopIteration):
            continue
    if len(matches) != 1:
        raise RuntimeError("Connect exactly one supported dedicated Xbox receiver, or select its MAC")
    return matches[0]


class Radio:
    name = "xboxwake0"

    def __init__(self, interface, channel, directory=None):
        self.interface = interface
        self.channel = channel
        self.journal = Path(directory) / "radio-state.json" if directory else None
        self.created = False
        self.changed = False
        self.was_up = False
        self.owns_journal = False

    def __enter__(self):
        try:
            if self.journal:
                self.recover()
            info = command("iw", "dev", self.interface, "info")
            if not re.search(r"^\s*type managed$", info, re.M):
                raise RuntimeError("Receiver must start in managed mode")
            link = command("ip", "-j", "link", "show", "dev", self.interface)
            self.was_up = "UP" in json.loads(link)[0]["flags"]
            # Do not silently seize an adapter associated with a real Wi-Fi network.
            if "Not connected" not in command("iw", "dev", self.interface, "link"):
                raise RuntimeError("Receiver is connected to Wi-Fi; choose a dedicated adapter")
            if self.journal:
                if (NET / self.name).exists():
                    raise RuntimeError("Monitor interface already exists without an ownership journal")
                identity = (NET / self.interface / "address").read_text().strip()
                from .storage import atomic_json
                atomic_json(self.journal, {"mac": identity, "was_up": self.was_up})
                self.owns_journal = True
            self.changed = True
            command("ip", "link", "set", "dev", self.interface, "down")
            command("iw", "dev", self.interface, "interface", "add", self.name, "type", "monitor")
            self.created = True
            command("ip", "link", "set", "dev", self.name, "up")
            command("iw", "dev", self.name, "set", "channel", str(self.channel), "NOHT")
            info = command("iw", "dev", self.name, "info")
            if not re.search(r"channel " + str(self.channel) + r"\b", info):
                raise RuntimeError("Driver did not accept the requested channel")
            return self
        except BaseException:
            self.close()
            raise

    def recover(self):
        if not self.journal.exists():
            return
        previous = json.loads(self.journal.read_text(encoding="utf-8"))
        identity = (NET / self.interface / "address").read_text().strip()
        if identity != previous["mac"]:
            raise RuntimeError("Recovery journal belongs to another receiver; restore that receiver first")
        monitor = (NET / self.name)
        if monitor.exists():
            # Refuse to delete a similarly named interface belonging to another radio.
            if (monitor / "phy80211").resolve() != (NET / self.interface / "phy80211").resolve():
                raise RuntimeError("Monitor interface belongs to another radio")
            command("iw", "dev", self.name, "del")
        command("ip", "link", "set", "dev", self.interface, "up" if previous["was_up"] else "down")
        self.journal.unlink()

    def close(self):
        if self.journal and self.owns_journal:
            try:
                # Journal recovery also covers a netlink command timing out after creation.
                self.recover()
                self.created = self.changed = self.owns_journal = False
                return []
            except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError):
                return ["Cannot restore owned receiver. Keep the recovery journal and reconnect it before uninstalling."]
        errors = []
        if self.created:
            try:
                command("iw", "dev", self.name, "del")
                self.created = False
            except (OSError, subprocess.SubprocessError):
                errors.append("Cannot remove monitor interface (receiver may be disconnected)")
        if self.changed:
            try:
                command("ip", "link", "set", "dev", self.interface, "up" if self.was_up else "down")
                self.changed = False
            except (OSError, subprocess.SubprocessError):
                errors.append("Cannot restore receiver link state (receiver may be disconnected)")
        if not errors and self.journal and self.owns_journal and not self.created and not self.changed:
            self.journal.unlink(missing_ok=True)
        return errors

    def __exit__(self, *_):
        import logging
        for error in self.close():
            logging.warning(error)


class Timeval(C.Structure):
    _fields_ = [("seconds", C.c_long), ("microseconds", C.c_long)]

class Header(C.Structure):
    _fields_ = [("timestamp", Timeval), ("caplen", C.c_uint32), ("length", C.c_uint32)]

class Program(C.Structure):
    _fields_ = [("length", C.c_uint), ("instructions", C.c_void_p)]


class Capture:
    def __init__(self, interface, addresses):
        self.interface = interface
        self.lib = C.CDLL(ctypes.util.find_library("pcap") or "libpcap.so.1")
        self.handle = None
        self.lib.pcap_open_live.argtypes = [C.c_char_p, C.c_int, C.c_int, C.c_int, C.c_char_p]
        self.lib.pcap_open_live.restype = C.c_void_p
        self.lib.pcap_datalink.argtypes = [C.c_void_p]
        self.lib.pcap_compile.argtypes = [C.c_void_p, C.POINTER(Program), C.c_char_p, C.c_int, C.c_uint32]
        self.lib.pcap_setfilter.argtypes = [C.c_void_p, C.POINTER(Program)]
        self.lib.pcap_freecode.argtypes = [C.POINTER(Program)]
        self.lib.pcap_next_ex.argtypes = [C.c_void_p, C.POINTER(C.POINTER(Header)), C.POINTER(C.POINTER(C.c_ubyte))]
        self.lib.pcap_close.argtypes = [C.c_void_p]
        self.lib.pcap_setnonblock.argtypes = [C.c_void_p, C.c_int, C.c_char_p]
        self.lib.pcap_get_selectable_fd.argtypes = [C.c_void_p]
        error = C.create_string_buffer(256)
        self.handle = self.lib.pcap_open_live(interface.encode(), 256, 0, 1000, error)
        if not self.handle:
            raise RuntimeError("Cannot open capture interface")
        try:
            if self.lib.pcap_setnonblock(self.handle, 1, error) != 0:
                raise RuntimeError("Cannot enable nonblocking capture")
            self.fd = self.lib.pcap_get_selectable_fd(self.handle)
            if self.fd < 0:
                raise RuntimeError("Capture interface has no selectable descriptor")
            if self.lib.pcap_datalink(self.handle) != 127:
                raise RuntimeError("Capture interface must provide radiotap headers")
            self.set_addresses(addresses)
        except BaseException:
            self.close()
            raise

    def set_addresses(self, addresses):
        # None is opt-in discovery; normal idle/active capture stays tightly filtered.
        if addresses is None:
            expression = "type mgt subtype probe-req"
        elif not addresses:
            expression = "0 = 1"
        else:
            from .config import mac
            checked = sorted(mac(address) for address in addresses)
            expression = "type mgt subtype probe-req and (" + " or ".join("wlan addr2 " + a for a in checked) + ")"
        program = Program()
        if self.lib.pcap_compile(self.handle, C.byref(program), expression.encode(), 1, 0xffffffff) != 0:
            raise RuntimeError("Cannot compile capture filter")
        try:
            if self.lib.pcap_setfilter(self.handle, C.byref(program)) != 0:
                raise RuntimeError("Cannot install capture filter")
        finally:
            self.lib.pcap_freecode(C.byref(program))

    def read(self):
        header, data = C.POINTER(Header)(), C.POINTER(C.c_ubyte)()
        result = self.lib.pcap_next_ex(self.handle, C.byref(header), C.byref(data))
        if result == 0:
            if not select.select([self.fd], [], [], 1.0)[0]:
                if not (NET / self.interface).exists():
                    raise RuntimeError("Receiver disconnected")
                return None
            result = self.lib.pcap_next_ex(self.handle, C.byref(header), C.byref(data))
        if result == 0:
            return None
        if result < 0:
            raise RuntimeError("Capture interrupted or receiver disconnected")
        return C.string_at(data, header.contents.caplen)

    def close(self):
        if self.handle:
            self.lib.pcap_close(self.handle)
            self.handle = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
