"""Local visual preview: no radio, no HA, no UDP send, no persistent changes."""
import json
from pathlib import Path
import signal
import struct
import sys
import threading
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"xboxwake/src"))
from xboxwake.options import MemoryOptions
from xboxwake.runtime import Runtime
from xboxwake.web import ApplicationServer

root=Path(__file__).resolve().parents[1]
options=json.loads((root/"examples/gamersff-options.json").read_text(encoding="utf-8"))
runtime=Runtime(options,MemoryOptions(options),preview=True)
runtime.set_radio(True)
server=ApplicationServer(("127.0.0.1",8765),runtime,allowed_peers=("127.0.0.1",),require_user=False)
stop=threading.Event()

def simulated_probe():
    return b"\x00\x00\x08\x00"+b"\x00"*4+struct.pack("<HH",0x40,0)+b"\xff"*6+bytes.fromhex("7eed8aa31204")+b"\xff"*6+b"\x00\x00"+b"\x00\x00\x01\x08\x82\x84\x8b\x96\x0c\x12\x18\x24"

def simulate():
    previous=None;since=0;last=0
    while not stop.wait(.1):
        with runtime.lock:
            runtime.discovery.tick()
            phase=runtime.discovery.phase
        now=time.monotonic()
        if phase!=previous: previous=phase;since=now
        if (phase=="listening" and now-last>1.3) or (phase=="await_on" and now-since>2):
            runtime.observe(simulated_probe());last=now

threading.Thread(target=simulate,daemon=True).start()
print("Preview only: http://127.0.0.1:8765",flush=True)
try:server.serve_forever(poll_interval=.5)
finally:stop.set();server.server_close()
