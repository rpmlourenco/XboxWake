import json
from pathlib import Path
import threading
import unittest
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from xboxwake.options import MemoryOptions
from xboxwake.runtime import Runtime
from xboxwake.web import ApplicationServer
from test_xboxwake import options


class WebTests(unittest.TestCase):
    def setUp(self):
        self.runtime=Runtime(options(),MemoryOptions(options()))
        self.server=ApplicationServer(("127.0.0.1",0),self.runtime,allowed_peers=("127.0.0.1",),require_user=True)
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={"poll_interval":.01},daemon=True)
        self.thread.start()
        self.base="http://127.0.0.1:"+str(self.server.server_port)

    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()

    def request(self,path,body=None,csrf=True,user=True):
        headers={}
        if user: headers["X-Remote-User-Id"]="test-user"
        if body is not None:
            headers["Content-Type"]="application/json"
            if csrf: headers["X-XboxWake-CSRF"]=self.server.csrf
        req=Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
        return urlopen(req,timeout=2)

    def test_requires_trusted_ingress_peer_and_user_identity(self):
        with self.assertRaises(HTTPError) as error:self.request("/api/state",user=False)
        self.assertEqual(error.exception.code,403)
        self.server.allowed_peers=frozenset({"172.30.32.2"})
        with self.assertRaises(HTTPError) as error:self.request("/api/state")
        self.assertEqual(error.exception.code,403)

    def test_csrf_and_invalid_input_cannot_mutate_settings(self):
        with self.assertRaises(HTTPError) as error:self.request("/api/settings",{"enabled":False},csrf=False)
        self.assertEqual(error.exception.code,403)
        self.assertTrue(self.runtime.snapshot()["enabled"])
        with self.assertRaises(HTTPError) as error:self.request("/api/settings",{"channel":999})
        self.assertEqual(error.exception.code,422)
        self.assertEqual(self.runtime.config.channel,165)

    def test_valid_update_applies_without_restart_and_headers_prevent_caching(self):
        with self.request("/api/settings",{"enabled":False}) as response:
            self.assertEqual(response.headers["Cache-Control"],"no-store")
            self.assertEqual(response.headers["X-Content-Type-Options"],"nosniff")
            self.assertFalse(json.load(response)["enabled"])

    def test_static_paths_are_explicit_and_never_serve_private_files(self):
        with self.request("/") as response:self.assertIn(b"XboxWake",response.read())
        with self.assertRaises(HTTPError) as error:self.request("/../options.json")
        self.assertEqual(error.exception.code,404)

    def test_oversized_request_is_rejected(self):
        with self.assertRaises(HTTPError) as error:self.request("/api/settings",{"unknown":"x"*17000})
        self.assertEqual(error.exception.code,422)
