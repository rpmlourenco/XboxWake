"""Small ingress-only HTTP interface. No framework, external assets or open LAN API."""
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import logging
from pathlib import Path
import secrets
from urllib.parse import urlsplit
from .options import StoreError
from . import __version__

STATIC = Path(__file__).parent / "static"
FILES = {"/": ("index.html", "text/html; charset=utf-8"),
         "/index.html": ("index.html", "text/html; charset=utf-8"),
         "/app.css": ("app.css", "text/css; charset=utf-8"),
         "/app.js": ("app.js", "text/javascript; charset=utf-8"),
         "/icon.png": ("icon.png", "image/png")}


class ApplicationServer(HTTPServer):
    allow_reuse_address = True

    def __init__(self, address, runtime, allowed_peers=("172.30.32.2",), require_user=True):
        self.runtime = runtime
        self.allowed_peers = frozenset(allowed_peers)
        self.require_user = require_user
        self.csrf = secrets.token_urlsafe(32)
        super().__init__(address, Handler)

    def get_request(self):
        request, address = super().get_request()
        request.settimeout(5)
        return request, address

    def handle_error(self, request, client_address):
        logging.warning("Web interface request failed")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def respond(self, status, value, content_type="application/json; charset=utf-8", cache=False):
        data = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=3600" if cache else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'self'; frame-ancestors 'self'; form-action 'self'")
        self.end_headers()
        self.wfile.write(data)

    def authorized(self, api=False):
        if self.client_address[0] not in self.server.allowed_peers:
            self.respond(403, {"error": "Abre o XboxWake através do Home Assistant."})
            return False
        if api and self.server.require_user and not self.headers.get("X-Remote-User-Id"):
            self.respond(403, {"error": "Sessão indisponível. Volta a abrir pelo Home Assistant."})
            return False
        return True

    def state(self):
        return dict(self.server.runtime.snapshot(), csrf=self.server.csrf)

    def do_GET(self):
        path = urlsplit(self.path).path
        if not self.authorized(path.startswith("/api/")):
            return
        if path == "/api/state":
            self.respond(200, self.state())
        elif path in FILES:
            name, content_type = FILES[path]
            file = STATIC / name
            if name == "icon.png" and not file.exists():
                file = Path(__file__).parents[2] / "icon.png"
            content = file.read_bytes()
            if name == "index.html":
                content = content.replace(b"__VERSION__", __version__.encode("ascii"))
            self.respond(200, content, content_type, cache=name != "index.html")
        else:
            self.respond(404, {"error": "Página não encontrada."})

    def do_POST(self):
        if not self.authorized(api=True):
            return
        if not hmac.compare_digest(self.headers.get("X-XboxWake-CSRF", ""), self.server.csrf):
            self.respond(403, {"error": "A sessão mudou. Atualiza a página e tenta novamente."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 16384 or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise ValueError("Pedido inválido.")
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError("Pedido inválido.")
            path = urlsplit(self.path).path
            if not path.startswith("/api/"):
                self.respond(404, {"error": "Ação não encontrada."})
                return
            self.server.runtime.action(path[5:], body)
            self.respond(200, self.state())
        except StoreError:
            self.respond(503, {"error": "Não foi possível guardar no Supervisor. A configuração anterior mantém-se. Tenta novamente."})
        except (ValueError, TypeError, KeyError, UnicodeError, RecursionError) as error:
            message = str(error)
            if message.startswith("Use a unicast"):
                message = "Indica um MAC válido, no formato AA:BB:CC:DD:EE:FF."
            elif "name must have" in message:
                message = "Usa um nome entre 1 e 80 caracteres."
            elif not message or len(message) > 160:
                message = "Confirma os campos e tenta novamente."
            self.respond(422, {"error": message})
