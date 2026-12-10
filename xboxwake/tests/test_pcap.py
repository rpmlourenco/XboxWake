import ctypes as C
import ctypes.util
import unittest
import sys
from xboxwake.radio import Header, Program
from test_xboxwake import frame


@unittest.skipUnless(sys.platform == "linux", "Linux libpcap test")
class KernelFilterTests(unittest.TestCase):
    def test_real_bpf_accepts_only_configured_probe_requests(self):
        lib = C.CDLL(ctypes.util.find_library("pcap") or "libpcap.so.1")
        lib.pcap_open_dead.argtypes = [C.c_int, C.c_int]
        lib.pcap_open_dead.restype = C.c_void_p
        lib.pcap_compile.argtypes = [C.c_void_p, C.POINTER(Program), C.c_char_p, C.c_int, C.c_uint32]
        lib.pcap_offline_filter.argtypes = [C.POINTER(Program), C.POINTER(Header), C.POINTER(C.c_ubyte)]
        lib.pcap_freecode.argtypes = [C.POINTER(Program)]
        lib.pcap_close.argtypes = [C.c_void_p]
        handle = lib.pcap_open_dead(127, 256)
        self.assertTrue(handle)
        program = Program()
        try:
            expression = b"type mgt subtype probe-req and (wlan addr2 7e:ed:8a:a3:12:03)"
            self.assertEqual(lib.pcap_compile(handle, C.byref(program), expression, 1, 0xffffffff), 0)
            try:
                for packet, expected in ((frame(), True), (frame(mac="7e:ed:8a:a3:12:04"), False),
                                         (frame(frame_control=0x80), False), (frame(radiotap_length=32), True)):
                    header = Header()
                    header.caplen = header.length = len(packet)
                    raw = (C.c_ubyte * len(packet)).from_buffer_copy(packet)
                    self.assertEqual(bool(lib.pcap_offline_filter(C.byref(program), C.byref(header), raw)), expected)
            finally:
                lib.pcap_freecode(C.byref(program))
        finally:
            lib.pcap_close(handle)
