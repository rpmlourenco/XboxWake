"""Synthetic hot-path benchmark. No HA requests, sockets, services or WOL."""
import json
from pathlib import Path
import resource
import struct
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "xboxwake/src"))
from xboxwake.detection import Attempts, probe_source
packet = b"\x00\x00\x08\x00" + b"\x00" * 4 + struct.pack("<HH", 0x40, 0) + b"\xff" * 6 + bytes.fromhex("7eed8aa31203") + b"\xff" * 6 + b"\x00\x00"
attempts = Attempts(12, 90)
count = 500000
start = time.process_time()
accepted = sum(attempts.accept(probe_source(packet), index * 0.001) for index in range(count))
elapsed = time.process_time() - start
print(json.dumps({"platform": "local Linux container / x86_64", "packets": count,
                  "cpu_seconds": round(elapsed, 4), "microseconds_per_packet": round(elapsed * 1e6 / count, 3),
                  "accepted_attempts": accepted, "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  "scope": "synthetic parser + retransmission suppression only; not radio capture or Raspberry Pi idle usage"}, indent=2))
