"""Only the app's own Supervisor options; never Home Assistant configuration."""
from copy import deepcopy
import json
from urllib.request import Request, urlopen
from .config import Config


class StoreError(Exception):
    pass


class SupervisorOptions:
    def __init__(self, token):
        self.token = token

    def request(self, method, path, body=None):
        headers = {"Authorization": "Bearer " + self.token}
        payload = None
        if body is not None:
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        request = Request("http://supervisor" + path, data=payload, headers=headers, method=method)
        try:
            with urlopen(request, timeout=3) as response:
                result = json.loads(response.read(524288).decode("utf-8"))
            if result.get("result") != "ok":
                raise StoreError()
            return result["data"]
        except (OSError, ValueError, KeyError):
            raise StoreError("Não foi possível contactar o Supervisor. Tenta novamente.") from None

    def port(self):
        port = self.request("GET", "/addons/self/info")["ingress_port"]
        if type(port) is not int or not 1 <= port <= 65535:
            raise StoreError("Porta da interface indisponível.")
        return port

    def update(self, mutate):
        # Read on user save only; preserve edits made in the native Configuration tab.
        options = deepcopy(self.request("GET", "/addons/self/info")["options"])
        mutate(options)
        options.pop("silence_seconds", None)
        options.pop("cooldown_seconds", None)
        for computer in options.get("computers", []):
            computer.pop("availability_entities", None)
        Config.load(options)
        self.request("POST", "/addons/self/options", {"options": options})
        return options


class MemoryOptions:
    """Explicit local preview/test storage; production always uses SupervisorOptions."""
    def __init__(self, options):
        self.options = deepcopy(options)

    def update(self, mutate):
        options = deepcopy(self.options)
        mutate(options)
        Config.load(options)
        self.options = options
        return deepcopy(options)
