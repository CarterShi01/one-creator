import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import unittest

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from oc_app.modules.account.adapters.sharing_client import SignedSharingClient, signing_message
from oc_app.modules.account.api.sharing import SharingTransportError


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def do_GET(self):
        self.respond()

    def do_POST(self):
        self.respond()

    def respond(self):
        raw = self.rfile.read(int(self.headers.get("content-length", "0")))
        self.server.requests.append((self.command, self.path, raw))
        proof = self.headers["x-oc-signature"]
        signature = base64.urlsafe_b64decode(proof + "=" * (-len(proof) % 4))
        message = signing_message(
            self.command, self.path, self.headers["x-oc-timestamp"],
            self.headers["x-oc-nonce"], raw,
        )
        try:
            self.server.public_key.verify(signature, message)
        except InvalidSignature:
            self.write(403, {"error": "invalid_instance_proof"})
            return
        if self.server.mode == "redirect":
            self.send_response(307)
            self.send_header("location", self.server.destination)
            self.send_header("content-length", "0")
            self.end_headers()
            return
        if self.server.mode == "bad-json":
            self.write(200, b"not-json")
            return
        if self.server.mode == "disabled":
            self.write(200, {"enabled": False})
            return
        self.write(200, {
            "enabled": True, "account": {"id": "account_1", "email": "one@example.test",
                                       "display_name": "One"}, "instance_id": "instance_1",
        })

    def write(self, status, value):
        raw = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class SharingClientTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.servers = []
        self.server = self.start_server()
        self.client = SignedSharingClient(
            origin=f"http://127.0.0.1:{self.server.server_port}",
            instance_id="instance_1",
            account={"owner_id": "account_1", "issuer": "https://id.test", "subject": "one"},
            signer=self.key.sign, allow_loopback=True,
        )

    def start_server(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.mode = "normal"
        server.public_key = self.key.public_key()
        server.requests = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.servers.append((server, thread))
        return server

    def tearDown(self):
        for server, thread in reversed(self.servers):
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_exact_raw_body_method_and_query_are_signed(self):
        self.client.request(
            "POST", "/api/sharing/send",
            query={"intent_id": "send_one", "folder": "sent"},
            payload={"subject": "分享 · 中文", "body": "exact bytes"},
        )
        method, path, raw = self.server.requests[-1]
        self.assertEqual(method, "POST")
        self.assertEqual(path, "/api/sharing/send?folder=sent&intent_id=send_one")
        self.assertIn("中文".encode(), raw)
        self.assertFalse(signing_message(method, path, "1", "n", raw).endswith(b"\n"))

    def test_bad_proof_retains_the_authoritative_error_status(self):
        self.client.signer = Ed25519PrivateKey.generate().sign
        with self.assertRaises(SharingTransportError) as failure:
            self.client.status()
        self.assertEqual(failure.exception.status_code, 403)
        self.assertFalse(failure.exception.uncertain)

    def test_redirect_never_forwards_a_package_and_is_not_a_definite_failed_send(self):
        destination = self.start_server()
        self.server.mode = "redirect"
        self.server.destination = f"http://127.0.0.1:{destination.server_port}/api/sharing/send"
        with self.assertRaises(SharingTransportError) as failure:
            self.client.request("POST", "/api/sharing/send", payload={"body": "private package"})
        self.assertEqual(failure.exception.status_code, 307)
        self.assertTrue(failure.exception.uncertain)
        self.assertEqual(destination.requests, [])
        self.assertEqual(len(self.server.requests), 1)

    def test_malformed_success_cannot_masquerade_as_a_sent_record(self):
        self.server.mode = "bad-json"
        with self.assertRaises(SharingTransportError) as failure:
            self.client.request("POST", "/api/sharing/send", payload={"body": "private"})
        self.assertTrue(failure.exception.uncertain)

    def test_explicit_disabled_status_is_distinct_from_malformed_or_wrong_binding(self):
        self.server.mode = "disabled"
        self.assertEqual(self.client.status(), {"enabled": False})
        self.server.mode = "normal"
        self.client.account["owner_id"] = "someone_else"
        with self.assertRaisesRegex(SharingTransportError, "binding_mismatch"):
            self.client.status()

    def test_remote_plaintext_credentialed_and_path_origins_are_rejected(self):
        for origin in (
            "http://remote.test", "https://user:secret@example.test",
            "https://example.test/a", "https://example.test?token=x", "ftp://example.test",
        ):
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                SignedSharingClient(
                    origin=origin, instance_id="i", account={},
                    signer=self.key.sign, allow_loopback=True,
                )

    def test_transport_timeout_is_bounded_and_not_a_twenty_second_upload_ceiling(self):
        self.assertEqual(self.client.timeout_seconds, 120)
        for value in (0, 301, True, 1.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                SignedSharingClient(
                    origin="https://official.test", instance_id="i", account={},
                    signer=self.key.sign, timeout_seconds=value,
                )

    def test_share_links_must_use_the_configured_official_origin_and_exact_item(self):
        share_id = "share_" + "x" * 24
        good = {"id": share_id, "share_url": self.client.origin + "/share/" + share_id}
        self.client.request = lambda *args, **kwargs: {"item": good}
        self.assertEqual(self.client.item(share_id)["item"]["share_url"], good["share_url"])
        for url in (
            "https://another.test/share/" + share_id,
            self.client.origin + "/share/another",
            self.client.origin + "/share/" + share_id + "?token=unexpected",
            "javascript:alert(1)",
        ):
            with self.subTest(url=url):
                self.client.request = lambda *args, **kwargs: {"item": {"id": share_id, "share_url": url}}
                with self.assertRaisesRegex(SharingTransportError, "link_origin_mismatch"):
                    self.client.item(share_id)
        self.client.request = lambda *args, **kwargs: {"item": {"id": share_id}}
        self.assertNotIn("share_url", self.client.item(share_id)["item"])
        self.client.request = lambda *args, **kwargs: {
            "state": "accepted", "item": {"id": share_id, "share_url": "https://another.test/share/" + share_id},
        }
        with self.assertRaises(SharingTransportError) as failure:
            self.client.send_status("accepted-intent")
        self.assertTrue(failure.exception.uncertain, "Invalid link metadata must not turn an accepted send into a safe new send")

    def test_share_origin_uses_browser_canonical_host_and_default_port(self):
        for configured, expected in (
            ("https://OFFICIAL.test:443/", "https://official.test"),
            ("https://official.test:8443", "https://official.test:8443"),
            ("http://LOCALHOST:80/", "http://localhost"),
            ("https://[2001:0db8::1]:443", "https://[2001:db8::1]"),
            ("https://xn--fsqu00a.test", "https://xn--fsqu00a.test"),
        ):
            with self.subTest(origin=configured):
                client = SignedSharingClient(
                    origin=configured, instance_id="i", account={},
                    signer=self.key.sign, allow_loopback=True,
                )
                self.assertEqual(client.origin, expected)
        with self.assertRaisesRegex(ValueError, "ascii_idna_hostname"):
            SignedSharingClient(
                origin="https://例子.test", instance_id="i", account={},
                signer=self.key.sign,
            )


if __name__ == "__main__":
    unittest.main()
