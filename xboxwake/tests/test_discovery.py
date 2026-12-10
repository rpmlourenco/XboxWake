import unittest
from xboxwake.discovery import Discovery, discovery_probe
from test_xboxwake import frame


def probe(address="7e:ed:8a:a3:12:04", seq=0, ssid=b""):
    packet = bytearray(frame(mac=address))
    packet[8+22:8+24] = seq.to_bytes(2, "little")
    return bytes(packet) + bytes((0,len(ssid))) + ssid + b"\x01\x08\x82\x84\x8b\x96\x0c\x12\x18\x24"


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.scan = Discovery(lambda: self.now)
        self.session = self.scan.begin("pc")

    def listening(self):
        self.now = 4
        self.scan.tick()
        self.assertEqual(self.scan.phase, "listening")

    def selected(self):
        self.listening()
        self.scan.observe(probe())
        ident = next(iter(self.scan.candidates.values()))["id"]
        self.scan.choose(self.session, ident, set())

    def verified(self):
        self.selected()
        self.scan.confirm_off(self.session)
        self.now += 6
        self.scan.tick()
        self.assertEqual(self.scan.phase, "await_on")
        self.scan.observe(probe(seq=192))
        self.assertEqual(self.scan.phase, "verified")

    def test_parser_accepts_empty_ssid_but_rejects_other_requests_and_truncation(self):
        self.assertEqual(discovery_probe(probe()), ("7e:ed:8a:a3:12:04",0))
        self.assertIsNone(discovery_probe(probe(ssid=b"unrelated-network")))
        self.assertIsNone(discovery_probe(frame()))
        self.assertIsNone(discovery_probe(probe()[:-1]))
        self.assertIsNone(discovery_probe(probe(address="ff:ff:ff:ff:ff:ff")))

    def test_background_addresses_are_excluded_and_candidates_are_bounded(self):
        self.scan.observe(probe())
        self.listening()
        self.scan.observe(probe(seq=192))
        self.assertFalse(self.scan.candidates)
        for number in range(1,40):
            self.scan.observe(probe(address="02:00:00:00:00:" + format(number,"02x")))
        self.assertEqual(len(self.scan.candidates),16)

    def test_requires_off_on_confirmation_not_first_packet(self):
        self.selected()
        with self.assertRaises(ValueError):
            self.scan.verified_address(self.session)
        self.scan.confirm_off(self.session)
        self.now += 4
        self.scan.observe(probe(seq=192))
        self.now += 4
        self.scan.tick()
        self.assertEqual(self.scan.phase,"quiet")
        self.now += 2
        self.scan.tick()
        self.assertEqual(self.scan.phase,"await_on")
        self.scan.observe(probe(seq=384))
        self.assertEqual(self.scan.verified_address(self.session),"7e:ed:8a:a3:12:04")

    def test_known_controller_and_forged_candidate_cannot_be_added(self):
        self.listening()
        self.scan.observe(probe())
        ident = next(iter(self.scan.candidates.values()))["id"]
        with self.assertRaises(ValueError): self.scan.choose(self.session,"invented",set())
        with self.assertRaises(ValueError): self.scan.choose(self.session,ident,{"7e:ed:8a:a3:12:04"})

    def test_timeout_and_cancel_restore_restricted_capture(self):
        self.assertTrue(self.scan.active)
        self.now = 46
        self.scan.tick()
        self.now = 90
        self.scan.tick()
        self.assertFalse(self.scan.active)
        self.now = 121
        with self.assertRaises(ValueError): self.scan.verified_address(self.session)
        self.scan.cancel()
        self.assertEqual(self.scan.phase,"idle")
        self.assertFalse(self.scan.candidates)
        self.assertFalse(self.scan.active)

    def test_repeated_frames_do_not_grow_candidate_storage(self):
        self.listening()
        for _ in range(500): self.scan.observe(probe())
        self.assertEqual(len(self.scan.candidates),1)
        self.assertEqual(next(iter(self.scan.candidates.values()))["count"],1)
