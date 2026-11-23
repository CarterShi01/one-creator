"""Offline contract and real local MCP transport tests; no models or Docker."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import yaml
from hermes.reported import EvidenceOutbox
from hermes.mcp_client import MCPClient, MCPError
from hermes.mock_runtime import ROOT, DIRECT_DEPENDENCIES, render, source_manifest
from hermes.instances.cron import jobs
from hermes.instances.cron.domain import CronInvalid
from hermes.resident_sender import report

REFS = {key: "opaque-" + key for key in ("run", "definition", "connection", "capability")}


def receipt(arguments, kind):
    provider = arguments["provider_ref"].split("://")[1]
    # Test receiver builds its response using the explicit public schema oracle.
    return {"structuredContent": {"ok": True, "receipt": RECEIPTS[arguments["idempotency_key"]]}}


RECEIPTS = {}


def expected(box, provider="hermes-mock-test"):
    row = box.pending(1)[0]
    args, kind, target, digest = report(row, provider)
    RECEIPTS[row["event_id"]] = {"kind": kind, "target_ref": target,
        "sequence": row["sequence"], "payload_digest": digest}
    return args


class SeparationTests(unittest.TestCase):
    def test_render_isolated(self):
        payload = render()
        self.assertEqual(len(payload["services"]), 12)
        for name, service in payload["services"].items():
            if name not in DIRECT_DEPENDENCIES:
                self.assertIn("hermes-mock/", service["image"])
            self.assertNotIn("container_name", service)
            self.assertEqual(service["networks"], ["mock"])
            self.assertTrue(all("oc_app" not in str(v) and "storage:" not in str(v) and
                                "contexture" not in str(v) for v in service.get("volumes", [])))
            self.assertNotIn("oc-app", service.get("depends_on", {}))

    def test_core_not_required(self):
        value = yaml.safe_load((ROOT / "ops/environments/core.yaml").read_text())
        dep = value["deployment"]
        self.assertFalse(any("hermes" in str(row) for row in dep["required_projects"]))
        self.assertFalse(any("hermes/instances" in row["id"] for row in value["units"]))
        self.assertNotIn("cron-schedules", dep["post_apply"])
        self.assertNotIn("hermes-agent", dep["core_project"]["source_ids"])
        self.assertEqual({row["id"] for row in source_manifest()}, {"hermes-agent", "hermes-webui"})

    def test_outbox_restart_conflict_and_order(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "events.sqlite3"
            box = EvidenceOutbox(path, "hermes", "cron")
            first = box.put("one", "run", "run_1", {"status": "running"})
            self.assertEqual(first, box.put("one", "run", "run_1", {"status": "running"}))
            with self.assertRaises(ValueError):
                box.put("one", "run", "run_1", {"status": "completed"})
            with self.assertRaises(ValueError):
                box.put("secret", "run", "run_1", {"api_key": "do-not-send"})
            second = box.put("two", "run", "run_1", {"status": "completed"})
            again = EvidenceOutbox(path, "hermes", "cron")
            self.assertEqual([first, second], [row["sequence"] for row in again.pending()])
            with self.assertRaises(ValueError):
                EvidenceOutbox(path, "hermes", "team")

    def test_missing_ack_keeps_pending(self):
        class Client:
            def invoke(self, ref, arguments):
                return {"structuredContent": {"accepted": True}}
        with tempfile.TemporaryDirectory() as folder:
            box = EvidenceOutbox(Path(folder) / "e.sqlite3", "hermes", "team")
            box.put("one", "connection", "mcp", {"state": "unavailable"})
            with self.assertRaises(ValueError):
                box.deliver_one(Client(), REFS, "hermes-mock-test")
            self.assertEqual(len(box.pending()), 1)

    def test_real_mcp_ack_and_replay(self):
        receipts = {}
        calls = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if body["method"] == "initialize":
                    response = json.dumps({"jsonrpc": "2.0", "id": body["id"],
                        "result": {"protocolVersion": "2025-03-26", "capabilities": {},
                                   "serverInfo": {"name": "test", "version": "1"}}}).encode()
                    self.send_response(200)
                    self.send_header("Mcp-Session-Id", "real-session-test")
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(response)))
                    self.end_headers()
                    self.wfile.write(response)
                    return
                if (self.headers.get("Mcp-Session-Id") != "real-session-test" or
                        self.headers.get("MCP-Protocol-Version") != "2025-03-26"):
                    self.send_error(400)
                    return
                if body["method"] == "notifications/initialized":
                    self.send_response(202)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                row = body["params"]["arguments"]["arguments"]
                calls.append((self.headers.get("Contexture-Select"), body["method"]))
                receipts[row["idempotency_key"]] = row["evidence_digest"]
                response = json.dumps({"jsonrpc": "2.0", "id": body["id"],
                    "result": receipt(row, "capability")}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(response)))
                self.end_headers()
                self.wfile.write(response)
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            client = MCPClient(f"http://127.0.0.1:{server.server_port}/mcp", "offline-test-identity")
            with tempfile.TemporaryDirectory() as folder:
                box = EvidenceOutbox(Path(folder) / "e.sqlite3", "hermes", "notebook")
                box.put("one", "capability", "oc-app", {"state": "unavailable", "tool_count": 0})
                expected(box)
                self.assertTrue(box.deliver_one(client, REFS, "hermes-mock-test"))
                self.assertFalse(box.deliver_one(client, REFS, "hermes-mock-test"))
                self.assertEqual(len(receipts), 1)
                self.assertEqual(calls, [("automation/reports", "tools/call")])
        finally:
            server.shutdown()
            thread.join()
            server.server_close()

    def test_cron_traversal(self):
        for ident in ("../x", "/tmp/x", ".", ".."):
            with self.assertRaises(CronInvalid):
                jobs.check_job_id(ident)

    def test_concurrent_duplicate_is_single_event(self):
        with tempfile.TemporaryDirectory() as folder:
            box = EvidenceOutbox(Path(folder) / "e.sqlite3", "hermes", "cron")
            with ThreadPoolExecutor(max_workers=4) as pool:
                sequences = list(pool.map(lambda _: box.put("same", "run", "run_1",
                    {"status": "completed"}), range(12)))
            self.assertEqual(len(set(sequences)), 1)
            self.assertEqual(len(box.pending()), 1)

    def test_delivery_retry_after_lost_ack(self):
        received = {}
        class Client:
            first = True
            def invoke(self, ref, arguments):
                row = arguments
                received[row["sequence"]] = row["evidence_digest"]
                if self.first:
                    self.first = False
                    raise MCPError("ack lost after durable receiver commit")
                return receipt(row, "run")
        with tempfile.TemporaryDirectory() as folder:
            box = EvidenceOutbox(Path(folder) / "e.sqlite3", "hermes", "cron")
            box.put("same", "run", "run_1", {"status": "completed"})
            client = Client()
            expected(box)
            with self.assertRaises(MCPError):
                box.deliver_one(client, REFS, "hermes-mock-test")
            self.assertEqual(len(box.pending()), 1)
            self.assertTrue(box.deliver_one(client, REFS, "hermes-mock-test"))
            self.assertEqual(len(received), 1)
            self.assertEqual(box.pending(), [])

    def test_bootstrap_preserves_native_data(self):
        from hermes.mock_bootstrap import prepare
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            jobs_file = home / "jobs.json"
            jobs_file.write_bytes(b'{"existing":"do-not-overwrite"}')
            sessions = home / "sessions.db"
            sessions.write_bytes(b"native-session-data")
            with patch.dict("os.environ", {"OC_TEAM_MODEL": "same-model",
                                            "OC_TEAM_MODEL_BASE_URL": "http://router.example/v1"}):
                prepare("team", home)
            value = yaml.safe_load((home / "config.yaml").read_text())
            self.assertEqual(value["model"]["default"], "same-model")
            self.assertEqual(value["model"]["api_key"], "${HERMES_MODEL_API_KEY}")
            self.assertEqual(value["mcp_servers"]["oc-app"]["url"], "${OC_MCP_URL}")
            self.assertEqual(jobs_file.read_bytes(), b'{"existing":"do-not-overwrite"}')
            self.assertEqual(sessions.read_bytes(), b"native-session-data")

    def test_mock_lifecycle_never_core_or_volume_delete(self):
        from hermes.mock.operate import commands
        with self.assertRaises(ValueError):
            commands("stop", Path("compose.yaml"), Path("private.env"), "one-creator")
        for action in ("up", "stop", "verify"):
            for command in commands(action, Path("compose.yaml"), Path("private.env"), "hermes-mock-local"):
                self.assertNotIn("down", command)
                self.assertNotIn("--volumes", command)
                self.assertIn("hermes-mock-local", command)
                if action == "up":
                    self.assertEqual(command[-3:], ["--wait", "--wait-timeout", "600"])

    def test_no_runtime_private_imports(self):
        for path in (ROOT / "hermes").rglob("*.py"):
            if "tests" in path.parts or path.name == "selftest_layout.py":
                continue
            text = path.read_text()
            for forbidden in ("from oc_app", "import oc_app", "from storage", "from team", "__import__(\"oc_app\")"):
                self.assertNotIn(forbidden, text, str(path))


if __name__ == "__main__":
    unittest.main()
