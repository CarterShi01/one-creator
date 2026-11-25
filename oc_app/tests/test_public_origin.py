"""One address for this OC: server-info and the Agent setup contract agree (resource-experience spec 8.1)."""
import asyncio
import json
import os
import unittest
from unittest.mock import patch

from oc_app.http_api.distribution import DistributionHttpApplication
from oc_app.http_api.public_origin import (
    configured_origin, instance_origin, origin_conflict, request_origin,
)
from oc_app.http_api.server_info import ServerInfoHttpApplication, server_info
from oc_app.modules.system.distribution.adapters.releases import ShellLauncherRenderer
from oc_app.modules.system.distribution.application.service import DistributionApplication

CLEAN = {"OC_PRIVATE_PUBLIC_ORIGIN": "", "OC_APP_PUBLIC_URL": ""}


def scope(host: str, proto: str = "", forwarded_host: str = "", path: str = "/v1/server-info") -> dict:
    headers = [(b"host", host.encode())] if host else []
    if proto:
        headers.append((b"x-forwarded-proto", proto.encode()))
    if forwarded_host:
        headers.append((b"x-forwarded-host", forwarded_host.encode()))
    return {"type": "http", "method": "GET", "path": path, "query_string": b"", "headers": headers}


async def call(app, request: dict) -> tuple[dict, bytes]:
    messages = []

    async def send(value):
        messages.append(value)

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    handled = await (app.try_handle(request, receive, send) if hasattr(app, "try_handle") else app(request, receive, send))
    assert handled is not False
    return messages[0], messages[1]["body"]


class OriginOrderTests(unittest.TestCase):
    def test_configured_order(self):
        both = {"OC_PRIVATE_PUBLIC_ORIGIN": "https://a.example/", "OC_APP_PUBLIC_URL": "https://b.example"}
        self.assertEqual(configured_origin(both), "https://a.example")
        self.assertEqual(configured_origin({"OC_APP_PUBLIC_URL": " https://b.example/ "}), "https://b.example")
        self.assertIsNone(configured_origin({}))
        self.assertIn("differ", origin_conflict(both) or "")
        self.assertIsNone(origin_conflict({"OC_PRIVATE_PUBLIC_ORIGIN": "https://a.example",
                                           "OC_APP_PUBLIC_URL": "https://a.example/"}))

    def test_configured_beats_request(self):
        env = {"OC_APP_PUBLIC_URL": "https://oc.example"}
        self.assertEqual(instance_origin(scope("127.0.0.1:8765"), env), "https://oc.example")

    def test_request_matrix(self):
        cases = {
            ("127.0.0.1:8765", ""): "http://127.0.0.1:8765",
            ("localhost:8765", ""): "http://localhost:8765",
            ("[::1]:8765", ""): "http://[::1]:8765",
            ("127.0.0.1:8765", "https"): "https://127.0.0.1:8765",
            # A private cloud behind a proxy that forgot X-Forwarded-Proto stays HTTPS.
            ("oc.example.com", ""): "https://oc.example.com",
            ("203.0.113.8", ""): "https://203.0.113.8",
            ("203.0.113.8", "http"): "https://203.0.113.8",
            ("oc.example.com", "https"): "https://oc.example.com",
        }
        for (host, proto), expected in cases.items():
            self.assertEqual(request_origin(scope(host, proto)), expected, (host, proto))
        self.assertEqual(request_origin(scope("127.0.0.1:1", forwarded_host="oc.example.com")), "https://oc.example.com")
        self.assertIsNone(request_origin(scope("")))
        self.assertIsNone(request_origin(scope("evil/path")))
        self.assertIsNone(instance_origin(None, {}))


class OneAddressTests(unittest.TestCase):
    def setUp(self):
        async def authenticate(_request):
            from contexture import Principal
            return Principal(subject="alice", claims={"credential_kind": "account_session"})
        self.distribution = DistributionHttpApplication(authenticate, DistributionApplication(None, ShellLauncherRenderer()))
        self.info = ServerInfoHttpApplication(authenticate)

    def both(self, request_host: str, proto: str = "") -> tuple[str | None, dict | None, int]:
        start, body = asyncio.run(call(self.info, scope(request_host, proto)))
        assert start["status"] == 200
        public = json.loads(body)["public_origin"]
        start, body = asyncio.run(call(self.distribution, scope(request_host, proto, path="/v1/distribution/setup")))
        return public, json.loads(body), start["status"]

    def test_server_info_and_setup_agree(self):
        for host, proto in (("127.0.0.1:8765", ""), ("oc.example.com", ""), ("203.0.113.8", "http"), ("oc.example.com", "https")):
            with patch.dict(os.environ, CLEAN):
                public, contract, status = self.both(host, proto)
            self.assertEqual(status, 200, (host, proto, contract))
            self.assertEqual(public, contract["oc_origin"], (host, proto))
            self.assertEqual(contract["direct_mcp"]["endpoint"], f"{public}/mcp")
        for env in ({"OC_PRIVATE_PUBLIC_ORIGIN": "https://a.example", "OC_APP_PUBLIC_URL": "https://a.example"},
                    {"OC_PRIVATE_PUBLIC_ORIGIN": "https://a.example", "OC_APP_PUBLIC_URL": ""},
                    {"OC_PRIVATE_PUBLIC_ORIGIN": "", "OC_APP_PUBLIC_URL": "https://b.example"},
                    {"OC_PRIVATE_PUBLIC_ORIGIN": "http://127.0.0.1:9000", "OC_APP_PUBLIC_URL": "http://127.0.0.1:9000"}):
            with patch.dict(os.environ, env):
                public, contract, status = self.both("127.0.0.1:1")
            self.assertEqual(status, 200, env)
            self.assertEqual(public, contract["oc_origin"], env)

    def test_refused_address_is_named(self):
        with patch.dict(os.environ, {"OC_PRIVATE_PUBLIC_ORIGIN": "http://203.0.113.8", "OC_APP_PUBLIC_URL": ""}):
            _public, error, status = self.both("127.0.0.1:1")
        self.assertEqual(status, 422)
        self.assertEqual(error, {"error": "invalid_setup_origin", "origin": "http://203.0.113.8",
                                 "detail": "invalid_setup_origin http://203.0.113.8"})

    def test_server_info_without_a_request_reads_the_environment_only(self):
        self.assertIsNone(server_info({})["public_origin"])
        self.assertEqual(server_info({"OC_APP_PUBLIC_URL": "https://b.example/"})["public_origin"], "https://b.example")


if __name__ == "__main__":
    unittest.main()
