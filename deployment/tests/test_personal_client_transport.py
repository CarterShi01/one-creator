"""Personal transport contract: Edge routing decisions and real device-grant logic.

The Edge fixture executes the same decisions as ``nginx.conf.template`` plus the
generated machine routes: ``/v1/*`` goes to OC App with the browser session
cookie and the public Host, machine routes go to OC App with cookies stripped,
and the removed Node Panel API (``/api/*``) is not forwarded. The OC App
HTTP/session layer and persistence ports are isolated test doubles; the real
browser session and identity handoff are covered by
``oc_app/tests/check_http_session.py``. These tests do not claim a live Nginx
image, WorkOS login, or production credentials.
"""
from __future__ import annotations

import base64
import contextlib
import copy
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[2]
SESSION = "oc1.personal-transport-fixture-browser-session"
CLIENT = "personal-transport-fixture-client-credential"
VERIFIER = "a" * 43
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()


def request(base, path, *, method="GET", body=None, headers=None):
    parsed = urlsplit(base)
    connection = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=5)
    try:
        payload = json.dumps(body).encode() if body is not None else None
        outgoing = {"accept": "application/json", **(headers or {})}
        if payload is not None:
            outgoing["content-type"] = "application/json"
        connection.request(method, path, body=payload, headers=outgoing)
        response = connection.getresponse()
        raw = response.read(64 * 1024)
        try:
            value = json.loads(raw)
        except ValueError:
            value = raw.decode()
        return response.status, value, dict(response.getheaders())
    finally:
        connection.close()


class FixtureStore:
    def __init__(self, path):
        self.factory = types.SimpleNamespace(path=path)
        self.values = []
        self.lock = threading.RLock()

    def transaction(self):
        return self.lock

    def rows(self, table):
        assert table == "oc_account_device"
        return copy.deepcopy(self.values)

    def save(self, table, rows):
        assert table == "oc_account_device"
        self.values = copy.deepcopy(rows)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def respond(self, status, value, headers=None):
        body = value.encode() if isinstance(value, str) else json.dumps(value).encode()
        self.send_response(status)
        for key, content in (headers or {}).items():
            if key.lower() not in {"content-length", "connection", "transfer-encoding"}:
                self.send_header(key, content)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        length = int(self.headers.get("content-length", "0"))
        if length > 16 * 1024:
            raise ValueError("fixture request too large")
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self):
        self.handle_request("GET")

    def do_POST(self):
        self.handle_request("POST")


class Authority(Handler):
    def handle_request(self, method):
        state = self.server.fixture
        path = urlsplit(self.path).path
        headers = {key.lower(): value for key, value in self.headers.items()}
        state.observations.append((method, path, headers))
        token = self.headers.get("Authorization", "").removeprefix("Bearer ")
        # OC App accepts the HttpOnly browser session cookie as well as Bearer.
        cookies = dict(
            item.strip().split("=", 1) for item in self.headers.get("Cookie", "").split(";")
            if "=" in item
        )
        session = token or cookies.get("oc_session", "")
        with state.sql.bind(state.store):
            if path == "/health/live":
                return self.respond(200, {"ok": True, "service": "oc-app"})
            if path == "/admission":
                rows = [{"h": hashlib.sha256(CLIENT.encode()).hexdigest(), "u": "owner", "e": "client"}] if state.issued else []
                return self.respond(200, {"principals": rows})
            if path == "/v1/account/self":
                if session != SESSION:
                    return self.respond(403 if token == CLIENT else 401, {"error": "account_session_required"})
                return self.respond(200, {"ok": True, "account": {
                    "id": "owner", "role": "owner", "session_epoch": 1,
                    "effective_permissions": ["account.manage"], "permission_revision": 1, "access_revision": 1,
                }, "projects": []})
            if method == "POST" and path == "/v1/account/device-authorizations":
                result = state.grants.start(**self.body())
                result.update(verification_uri=state.origin + "/link",
                              verification_uri_complete=state.origin + "/link?request=" + result["user_code"])
                return self.respond(201, result)
            if method == "POST" and path.endswith("/device-authorizations/exchange"):
                body = self.body()
                def issue(row):
                    state.issued += 1
                    return {"ok": True, "client_credential": CLIENT, "credential_label": "fixture-client",
                            "principal_ref": "principal://owner", "machine_ref": row["machine_ref"], "agent": row["agent"]}
                result = state.grants.exchange(body["authorization_code"], body["code_verifier"], issue)
                return self.respond(200 if result.get("ok") else 400, result)
            prefix = "/v1/account/device-authorizations/"
            if path.startswith(prefix):
                if session != SESSION:
                    return self.respond(403 if token == CLIENT else 401, {"error": "account_session_required"})
                code = path[len(prefix):]
                result = state.grants.approve(code, owner="owner") if method == "POST" else state.grants.get(code)
                return self.respond(200 if result.get("ok") else 404, result)
            if path.startswith("/bundle/"):
                return self.respond(200 if token == CLIENT and state.issued else 401,
                                    {"ok": token == CLIENT and bool(state.issued)})
            if path == "/v1/account/hands":
                return self.respond(200 if token == CLIENT and state.issued else 401,
                                    {"ok": token == CLIENT and bool(state.issued), "hands": []})
            if path == "/oc":
                return self.respond(200, "OC_APP_BASE_URL=" + state.origin)
            if path == "/v1/auth/start":
                return self.respond(302, "", {"Location": "https://home.example.test/api/home/identity-handoff"
                                                          "?instance_id=personal-transport-test"})
            if path.startswith("/v1/"):
                return self.respond(401 if session != SESSION else 404, {"error": "not_found"})
            return self.respond(404, {"error": "not_found"})


class Edge(Handler):
    """Execute the generated location/auth decisions against real HTTP peers."""
    def handle_request(self, method):
        state = self.server.fixture
        path = urlsplit(self.path).path
        exact = next((r for r in state.routes if path == r["path"] and r["match"] == "exact"), None)
        if exact is None and path.startswith("/v1/"):
            target, machine = state.authority, False
        elif exact is None and path.startswith("/api/"):
            return self.respond(404, {"error": "not_forwarded"})
        else:
            row = next((r for r in state.routes if path == r["path"] if r["match"] == "exact"), None)
            if row is None:
                row = next((r for r in state.routes if r["match"] == "prefix" and path.startswith(r["path"])), None)
            if row is None:
                return self.respond(404, {"error": "not_forwarded"})
            if row["auth"] == "bearer" and not self.headers.get("authorization", "").startswith("Bearer "):
                return self.respond(401, {"error": "unauthorized"})
            target, machine = state.authority, True
        outgoing = {key: value for key, value in self.headers.items()
                    if key.lower() not in {"host", "forwarded", "x-forwarded-host", "x-forwarded-for",
                                           "x-forwarded-proto", "x-real-ip", "content-length"}}
        if machine:
            outgoing = {key: value for key, value in outgoing.items() if key.lower() != "cookie"}
        outgoing.update({"Host": "oc-app:8932" if machine else self.headers.get("Host", ""),
                         "X-Forwarded-Proto": "http", "X-Real-IP": "127.0.0.1", "X-Forwarded-For": "127.0.0.1"})
        body = self.body() if method == "POST" else None
        status, value, headers = request(target, self.path, method=method, body=body, headers=outgoing)
        self.respond(status, value, headers)


class PersonalClientTransportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Import only the dependency-light owning adapter, without the package
        # aggregate's unrelated Contexture/CLI adapters.
        package = types.ModuleType("personal_transport_account_fixture")
        package.__path__ = [str(ROOT / "oc_app" / "modules" / "account" / "adapters")]
        sys.modules[package.__name__] = package
        cls.grants = importlib.import_module(package.__name__ + ".device_authorizations")
        cls.sql = importlib.import_module(package.__name__ + ".sql_store")
        program = """
import {readFileSync} from 'node:fs';
import {machineSurface,renderMachineRoutes} from './deployment/server/generate-machine-routes.mjs';
const source=readFileSync('./deployment/server/public-surface.generated.ts','utf8');
console.log(JSON.stringify({routes:machineSurface(source),config:renderMachineRoutes(source)}));
"""
        result = subprocess.run(["node", "--input-type=module", "-e", program], cwd=ROOT,
                                capture_output=True, text=True, check=True, timeout=15)
        cls.generated = json.loads(result.stdout)

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix=".oc-personal-transport-tests-", dir=ROOT)
        self.addCleanup(self.directory.cleanup)
        self.store = FixtureStore(Path(self.directory.name) / "private.db")
        self.issued, self.observations = 0, []
        self.routes = [{"path": "/health/live", "match": "exact", "auth": "anonymous"}, *self.generated["routes"]]
        self.authority_server = self.serve(Authority)
        self.authority = f"http://127.0.0.1:{self.authority_server.server_port}"
        self.edge_server = self.serve(Edge)
        self.origin = f"http://127.0.0.1:{self.edge_server.server_port}"

    def serve(self, handler):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        server.fixture = self
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        def stop():
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive())
        self.addCleanup(stop)
        return server

    def start_request(self):
        status, value, _ = request(self.origin, "/v1/account/device-authorizations", method="POST", body={
            "agent": "mcp", "machine_ref": "machine://personal-worker", "machine_label": "Personal worker",
            "code_challenge": CHALLENGE,
        })
        self.assertEqual(status, 201)
        self.assertEqual(value["verification_uri_complete"], self.origin + "/link?request=" + value["user_code"])
        return value["user_code"]

    def test_start_private_browser_approval_and_one_shot_exchange(self):
        code = self.start_request()
        path = "/v1/account/device-authorizations/" + code
        self.assertEqual(request(self.origin, path)[0], 401)
        self.assertEqual(request(self.origin, path, method="POST", body={}, headers={
            "X-OC-User": "owner", "X-Forwarded-User": "owner",
        })[0], 401)
        self.assertEqual(request(self.origin, path, headers={"Cookie": "oc_home_session=official-only"})[0], 401)
        self.assertEqual(request(self.origin, "/api/device-authorizations/" + code,
                                 headers={"Cookie": "oc_session=" + SESSION})[0], 404)
        browser = {"Cookie": "oc_session=" + SESSION}
        status, detail, _ = request(self.origin, path, headers=browser)
        self.assertEqual(status, 200)
        forwarded = self.observations[-1][2]
        self.assertEqual(forwarded["cookie"], "oc_session=" + SESSION)
        self.assertEqual(forwarded["host"], urlsplit(self.origin).netloc)
        self.assertEqual(detail["machine_ref"], "machine://personal-worker")
        status, approval, _ = request(self.origin, path, method="POST", body={}, headers=browser)
        self.assertEqual(status, 200)
        self.assertIn("authorization_code", approval)
        self.assertNotIn("client_credential", approval)
        self.assertNotIn(approval["authorization_code"], json.dumps(self.store.values))
        exchange = "/v1/account/device-authorizations/exchange"
        bad = {"authorization_code": approval["authorization_code"], "code_verifier": "b" * 43}
        self.assertEqual(request(self.origin, exchange, method="POST", body=bad)[0], 400)
        good = {**bad, "code_verifier": VERIFIER}
        status, enrolled, _ = request(self.origin, exchange, method="POST", body=good)
        self.assertEqual(status, 200)
        self.assertEqual(enrolled["client_credential"], CLIENT)
        self.assertEqual(request(self.origin, exchange, method="POST", body=good)[0], 400)
        self.assertEqual(self.issued, 1)
        self.assertEqual(request(self.origin, path, method="POST", body={},
                                 headers={"Authorization": "Bearer " + CLIENT})[0], 403)
        other = FixtureStore(Path(self.directory.name) / "official-home.db")
        with self.sql.bind(other):
            self.assertEqual(self.grants.get(code)["error"], "not_found")

    def test_generated_allowlist_refuses_private_routes_and_overwrites_metadata(self):
        for path in ("/bundle/client", "/v1/account/hands", "/v1/distribution/targets/client/manifest"):
            self.assertEqual(request(self.origin, path)[0], 401)
        self.assertEqual(request(self.origin, "/bundle/client",
                                 headers={"Authorization": "Bearer invalid", "Cookie": "oc_session=" + SESSION})[0], 401)
        # The removed Panel API is not forwarded anywhere.
        for path in ("/api/health", "/api/me", "/api/oidc/.well-known/openid-configuration"):
            self.assertEqual(request(self.origin, path, headers={"Cookie": "oc_session=" + SESSION})[0], 404)
        # /v1 is the OC App human API: every path reaches OC App, which owns
        # authentication; the Edge no longer narrows it to the machine rows.
        self.assertEqual(request(self.origin, "/v1/account/self", headers={"Cookie": "oc_session=" + SESSION})[0], 200)
        self.assertEqual(request(self.origin, "/v1/account/self", headers={"Authorization": "Bearer " + SESSION})[0], 200)
        self.assertEqual(request(self.origin, "/v1/not-public")[0], 401)
        self.assertEqual(request(self.origin, "/v1/not-public", headers={"Cookie": "oc_session=" + SESSION})[0], 404)
        status, _, _ = request(self.origin, "/v1/account/self", headers={
            "Forwarded": "host=spoof.invalid;proto=https", "X-Forwarded-Host": "spoof.invalid",
            "X-Forwarded-For": "203.0.113.8", "X-Forwarded-Proto": "https", "Cookie": "oc_session=" + SESSION,
        })
        self.assertEqual(status, 200)
        human = self.observations[-1][2]
        self.assertEqual(human["host"], urlsplit(self.origin).netloc)
        self.assertEqual(human["x-forwarded-for"], "127.0.0.1")
        self.assertEqual(human["x-forwarded-proto"], "http")
        self.assertNotIn("x-forwarded-host", human)
        self.assertNotIn("forwarded", human)
        status, health, _ = request(self.origin, "/health/live", headers={
            "Host": "spoof.invalid", "Forwarded": "host=spoof.invalid;proto=https",
            "X-Forwarded-Host": "spoof.invalid", "X-Forwarded-For": "203.0.113.8",
            "X-Forwarded-Proto": "https", "Cookie": "oc_session=" + SESSION,
        })
        self.assertEqual((status, health["service"]), (200, "oc-app"))
        headers = self.observations[-1][2]
        self.assertEqual(headers["host"], "oc-app:8932")
        self.assertEqual(headers["x-forwarded-for"], "127.0.0.1")
        self.assertEqual(headers["x-forwarded-proto"], "http")
        self.assertNotIn("x-forwarded-host", headers)
        self.assertNotIn("forwarded", headers)
        self.assertNotIn("cookie", headers)
        status, bootstrap, _ = request(self.origin, "/oc", headers={
            "X-Forwarded-Host": "spoof.invalid", "X-Forwarded-Proto": "https",
        })
        self.assertEqual(status, 200)
        self.assertIn(self.origin, bootstrap)
        self.assertNotIn("spoof.invalid", bootstrap)

    def test_private_login_reaches_oc_app_with_return_target(self):
        status, _, headers = request(self.origin, "/v1/auth/start?return_to=%2Flink%3Frequest%3DABCD-EFGH",
                                     headers={"X-Forwarded-Host": "spoof.invalid"})
        self.assertEqual(status, 302)
        method, path, forwarded = self.observations[-1]
        self.assertEqual((method, path), ("GET", "/v1/auth/start"))
        self.assertNotIn("x-forwarded-host", forwarded)
        self.assertEqual(forwarded["host"], urlsplit(self.origin).netloc)
        target = urlsplit({key.lower(): value for key, value in headers.items()}["location"])
        self.assertEqual((target.scheme, target.netloc, target.path),
                         ("https", "home.example.test", "/api/home/identity-handoff"))
        self.assertIn("instance_id=personal-transport-test", target.query)

    def test_source_configuration_pins_origin_and_retains_owner_claim_routes(self):
        import yaml
        compose = yaml.safe_load((ROOT / "deployment" / "server" / "compose.yaml").read_text())
        environment = compose["services"]["oc-app"]["environment"]
        private = "${OC_PRIVATE_PUBLIC_ORIGIN:?private Cockpit origin required}"
        self.assertEqual(environment["OC_APP_PUBLIC_URL"], private)
        self.assertEqual(environment["OC_APP_AUTH_ISSUER"], private)
        self.assertEqual(environment["OC_APP_AUTH_RESOURCE"], private + "/mcp")
        self.assertEqual(environment["OC_DEVICE_VERIFICATION_URL"], private + "/link")
        self.assertNotIn("panel", compose["services"])
        self.assertEqual(environment["OC_IDENTITY_PROVIDER"], "home_handoff")
        self.assertEqual(environment["OC_PRIVATE_PUBLIC_ORIGIN"], private)
        self.assertEqual(environment["OC_OIDC_ISSUER"], private + "/v1/oidc")
        self.assertTrue(environment["OC_APP_ALLOWED_ORIGINS"].startswith(private + ","))
        omnigent = compose["services"]["omnigent-server"]["environment"]
        self.assertEqual(omnigent["OMNIGENT_OIDC_ISSUER"], private + "/v1/oidc")
        self.assertEqual(omnigent["OMNIGENT_OIDC_INTERNAL_BASE_URL"], "http://oc-app:8932")
        self.assertEqual(compose["services"]["oc-app"]["depends_on"], {
            "kanboard": {"condition": "service_healthy"},
            "prefect-server": {"condition": "service_healthy"},
        })
        self.assertEqual(compose["services"]["omnigent-server"]["depends_on"], {
            "omnigent-postgres": {"condition": "service_healthy"},
            "oc-app": {"condition": "service_healthy"},
        })
        self.assertEqual(compose["services"]["edge"]["depends_on"], {
            "oc-app": {"condition": "service_healthy"},
            "omnigent-server": {"condition": "service_healthy"},
        })
        nginx = (ROOT / "deployment" / "server" / "nginx.conf.template").read_text()
        for path in ["/account", "/console", "/app"]:
            self.assertIn("location = " + path + " { return 303 ${OC_OFFICIAL_HOME_ORIGIN}/account$is_args$args; }", nginx)
        self.assertIn("include /etc/nginx/oc-machine-routes.conf;", nginx)
        self.assertIn("location /v1/ {\n        include /etc/nginx/oc-app-human-proxy.conf;", nginx)
        human = (ROOT / "deployment" / "server" / "oc-app-human-proxy.conf").read_text()
        self.assertIn("proxy_set_header Cookie $http_cookie;", human)
        self.assertIn("proxy_set_header Host $http_host;", human)
        shared = (ROOT / "deployment" / "server" / "oc-app-proxy.conf").read_text()
        self.assertIn("proxy_set_header Host oc-app:8932;", shared)
        self.assertIn('proxy_set_header X-Forwarded-Host "";', shared)
        self.assertIn("proxy_set_header X-Forwarded-For $remote_addr;", shared)
        self.assertNotIn("$proxy_add_x_forwarded_for", nginx + shared + human)
        self.assertNotIn("location = /v1/", self.generated["config"])
        self.assertNotIn("location ^~ /v1/", self.generated["config"])
        self.assertIn("location = /api/setup", self.generated["config"])


if __name__ == "__main__":
    unittest.main()
