"""Offline structural validation; never calls Home Assistant or sends packets."""
import json
from pathlib import Path
import sys
import yaml
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "xboxwake/src"))
from xboxwake.config import Config
from xboxwake import __version__

config = yaml.safe_load((ROOT / "xboxwake/config.yaml").read_text(encoding="utf-8"))
assert config["version"] == __version__
assert set(config["privileged"]) == {"NET_ADMIN", "NET_RAW"}
assert not any(config.get(key) for key in ("map", "docker_api", "kernel_modules", "full_access", "host_dbus", "hassio_api", "homeassistant_api", "services"))
assert config["ingress"] and config["ingress_port"] == 0 and not config.get("ports")
assert set(config["options"]) == set(config["schema"])
Config.load(config["options"])
Config.load(json.loads((ROOT / "examples/gamersff-options.json").read_text(encoding="utf-8")))
for path in ROOT.rglob("*.yaml"):
    yaml.safe_load(path.read_text(encoding="utf-8"))
for lang in ("en", "pt"):
    labels = yaml.safe_load((ROOT / f"xboxwake/translations/{lang}.yaml").read_text(encoding="utf-8"))["configuration"]
    assert set(labels) == set(config["schema"])
print("Configuration, translations, YAML and GamerSFF example valid")
