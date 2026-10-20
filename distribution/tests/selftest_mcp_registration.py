#!/usr/bin/env python3
"""An enrolled Client adds a generic MCP host without replacing other Hands."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from distribution.client import mcp_registration as registration
from distribution.client.credential_lifecycle import revoke, revoke_all
from distribution.client.state.layout import ClientLayout, atomic_private_write


class Handler(BaseHTTPRequestHandler):
    def do_DELETE(self):
        self.server.deleted.append(self.path)
        self.send_response(200)
        self.send_header("Content-Length", "11")
        self.end_headers()
        self.wfile.write(b'{"ok":true}')

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, self.headers.get("Authorization"), request))
        result = {"ok": True, "kind": "hand", "engine": "mcp", "label": request["label"], "token": "mcp-private"}
        if self.server.malformed:
            result.pop("token")
        body = json.dumps(result).encode()
        self.send_response(self.server.status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


class RegistrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="oc-mcp-registration-")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.layout = ClientLayout(self.home / ".oc/client").ensure()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.requests = []
        self.server.deleted = []
        self.server.status = 201
        self.server.malformed = False
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        values = {
            "app-base-url": f"http://127.0.0.1:{self.server.server_port}\n",
            "credentials/client-device": "manager-private\n",
            "credentials/hands/claude-code": "claude-private\n",
            "credentials/index.json": json.dumps({"schema": "oc.client-credentials/1", "credentials": {
                "client-device": {"kind": "client", "label": "machine-client"},
                "claude-code": {"kind": "hand", "label": "machine-claude"},
            }}),
            "targets.json": '["claude-code"]', "hand-adapter-mode": "native\n",
            "desired.json": '{"components":{"omnigent-host":"present"}}',
        }
        for rel, text in values.items():
            atomic_private_write(self.layout.root / rel, text.encode())
        self.environment = patch.dict(os.environ, {}, clear=False)
        self.environment.start()
        self.addCleanup(self.environment.stop)
        for name in ("OC_APP_BASE_URL", "OC_TOKEN"):
            os.environ.pop(name, None)

    def snapshot(self):
        return {str(p.relative_to(self.layout.root)): p.read_bytes()
                for p in self.layout.root.rglob("*") if p.is_file() and p.name != ".lock"}

    def test_append_and_repeat_preserve_existing_state(self):
        before = self.snapshot()
        declaration = registration.register(layout=self.layout)
        self.assertEqual(declaration["transport"]["args"], ["mcp", "proxy", "--hand", "mcp"])
        for rel, body in before.items():
            if rel not in {"credentials/index.json", "targets.json"}:
                self.assertEqual((self.layout.root / rel).read_bytes(), body)
        index = json.loads((self.layout.root / "credentials/index.json").read_text())
        self.assertEqual(index["credentials"]["claude-code"], {"kind": "hand", "label": "machine-claude"})
        self.assertEqual(json.loads((self.layout.root / "targets.json").read_text()), ["claude-code", "mcp"])
        after = self.snapshot()
        self.assertEqual(registration.register(layout=self.layout), declaration)
        self.assertEqual(self.snapshot(), after)
        self.assertEqual(len(self.server.requests), 1)
        self.assertEqual(self.server.requests[0][:2], ("/v1/account/hands", "Bearer manager-private"))
        for rel in after:
            self.assertEqual((self.layout.root / rel).stat().st_mode & 0o777, 0o600)

    def test_http_rejection_leaves_state_unchanged(self):
        before = self.snapshot()
        self.server.status = 403
        with self.assertRaisesRegex(RuntimeError, "HTTP 403"):
            registration.register(layout=self.layout)
        self.assertEqual(self.snapshot(), before)

    def test_ambiguous_issuance_does_not_retry_or_replace_existing_hands(self):
        self.server.malformed = True
        with self.assertRaisesRegex(RuntimeError, "invalid response"):
            registration.register(layout=self.layout)
        with self.assertRaisesRegex(RuntimeError, "uncertain"):
            registration.register(layout=self.layout)
        self.assertEqual(len(self.server.requests), 1)
        self.assertEqual(json.loads((self.layout.root / "targets.json").read_text()), ["claude-code"])

    def test_failed_local_commit_resumes_without_issuing_again(self):
        original = registration._write
        def fail_targets(path, value):
            if path.name == "targets.json":
                raise OSError("injected local write failure")
            original(path, value)
        with patch.object(registration, "_write", fail_targets):
            with self.assertRaises(OSError):
                registration.register(layout=self.layout)
        registration.register(layout=self.layout)
        self.assertEqual(len(self.server.requests), 1)
        self.assertFalse((self.layout.root / "credentials/mcp-registration-pending.json").exists())

    def test_existing_contract_collision_prevents_issuance(self):
        atomic_private_write(self.layout.root / "mcp-registration.json", b'{"custom":true}')
        before = self.snapshot()
        with self.assertRaisesRegex(RuntimeError, "refusing to overwrite"):
            registration.register(layout=self.layout)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.server.requests, [])

    def test_concurrent_cli_register_is_single_issuance_and_never_prints_tokens(self):
        env = {**os.environ, "HOME": str(self.home), "OC_CLIENT_HOME": str(self.layout.root),
               "OC_CLIENT_LIB_ROOT": str(ROOT), "OC_TOKEN": "ambient-must-not-be-used"}
        processes = [subprocess.Popen(
            ["bash", str(ROOT / "distribution/cli/oc"), "mcp", "register"],
            cwd="/tmp", env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        ) for _ in range(2)]
        try:
            for process in processes:
                stdout, stderr = process.communicate(timeout=15)
                self.assertEqual(process.returncode, 0, stderr)
                self.assertEqual(json.loads(stdout)["name"], "oc-app")
                self.assertNotIn("private", stdout + stderr)
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                    process.wait()
        self.assertEqual(len(self.server.requests), 1)

    def test_missing_device_identity_does_not_use_ambient_token(self):
        (self.layout.root / "credentials/client-device").unlink()
        with patch.dict(os.environ, {"OC_TOKEN": "ambient"}):
            with self.assertRaises(RuntimeError):
                registration.register(layout=self.layout)
        self.assertEqual(self.server.requests, [])

    def test_management_endpoint_ignores_ambient_override(self):
        with patch.dict(os.environ, {"OC_APP_BASE_URL": "http://127.0.0.1:1"}):
            registration.register(layout=self.layout)
        self.assertEqual(len(self.server.requests), 1)

    def test_transient_http_rejection_retains_recovery_label(self):
        self.server.status = 408
        with self.assertRaisesRegex(RuntimeError, "HTTP 408"):
            registration.register(layout=self.layout)
        with self.assertRaisesRegex(RuntimeError, "uncertain"):
            registration.register(layout=self.layout)
        self.assertEqual(len(self.server.requests), 1)

    def test_pending_issuance_blocks_leave_and_device_revocation(self):
        original = registration._write
        def fail_index(path, value):
            if path.name == "index.json":
                raise OSError("injected failure before index")
            original(path, value)
        with patch.object(registration, "_write", fail_index):
            with self.assertRaises(OSError):
                registration.register(layout=self.layout)
        for subject in ("mcp", "client-device"):
            with self.assertRaisesRegex(RuntimeError, "pending"):
                revoke(subject, layout=self.layout)
        self.assertTrue((self.layout.root / "credentials/client-device").exists())
        with self.assertRaisesRegex(RuntimeError, "pending"):
            revoke_all(layout=self.layout)
        self.assertEqual(self.server.deleted, [])
        registration.register(layout=self.layout)
        self.assertEqual(len(self.server.requests), 1)

    def test_revoke_all_sweeps_added_hand_before_device(self):
        registration.register(layout=self.layout)
        revoke_all(layout=self.layout)
        self.assertEqual(len(self.server.deleted), 3)
        self.assertTrue(self.server.deleted[-1].endswith("/client/machine-client"))
        self.assertEqual(json.loads((self.layout.root / "targets.json").read_text()), [])
        self.assertFalse((self.layout.root / "credentials/client-device").exists())

    def test_leave_all_preserves_client_when_registration_needs_recovery(self):
        self.server.malformed = True
        with self.assertRaises(RuntimeError):
            registration.register(layout=self.layout)
        # There are no target adapters left; only pending MCP issuance remains.
        atomic_private_write(self.layout.root / "targets.json", b'[]')
        marker = self.layout.root / "lib/preserved.txt"
        atomic_private_write(marker, b"installed Client must remain")
        ledger = self.layout.root / "installations/client.json"
        atomic_private_write(ledger, b'{"schema":"oc.installed-state/1"}')
        env = {**os.environ, "HOME": str(self.home), "OC_CLIENT_HOME": str(self.layout.root),
               "OC_CLIENT_LIB_ROOT": str(ROOT)}
        result = subprocess.run(
            ["bash", str(ROOT / "distribution/cli/oc"), "leave", "--all", "--yes"],
            cwd="/tmp", env=env, capture_output=True, text=True, timeout=15,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("保留 Client", result.stderr)
        self.assertTrue(marker.exists() and ledger.exists())
        self.assertTrue((self.layout.root / "credentials/client-device").exists())
        self.assertEqual(self.server.deleted, [])


if __name__ == "__main__":
    unittest.main()