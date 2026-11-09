"""Offline tests for the native (container-free) Personal runtime."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from deployment.native import lifecycle, services, state
from deployment.native.bundle import RuntimeBundle
from deployment.native.services import ServiceSpec
from deployment.native.supervisor import STOP_FILE, Supervisor, is_running, read_state


def _public_key() -> str:
    pem = Ed25519PrivateKey.generate().public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    return base64.b64encode(pem).decode()


def _bundle(root: Path) -> RuntimeBundle:
    return RuntimeBundle(
        release_id="1.2.3-abcdefabcdef", official_home="https://home.example.com",
        python=Path(sys.executable), core_paths=(root / "product", root / "core"),
        omnigent_python=Path(sys.executable), omnigent_paths=(root / "omnigent",),
        web_root=None, omnigent_web_root=None, packaged=True,
    )


class _Directory(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        os.chmod(self.base, 0o700)
        self.root = self.base / "OC" / "instance"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def initialize(self, **kwargs):
        return state.initialize(self.root, release_id="1.2.3-abcdefabcdef",
                                official_home="https://home.example.com",
                                handoff_public_key_b64=_public_key(), **kwargs)


class StateTest(_Directory):
    def test_initialize_is_idempotent_and_owner_private(self) -> None:
        first = self.initialize()
        placement = state.load_placement(self.root)
        self.assertEqual(first["origin"], placement.origin)
        self.assertNotEqual(placement.oc_port, placement.workbench_port)
        secrets_before = state.load_secrets(self.root)
        second = self.initialize()
        self.assertEqual(second["instance_id"], first["instance_id"])
        self.assertFalse(second["secrets_created"])
        self.assertEqual(state.load_secrets(self.root), secrets_before)
        self.assertIn("OC_OMNIGENT_MACHINE_CLIENT_SECRET_HASH", secrets_before)
        if os.name != "nt":
            for path in (self.root, self.root / "config", self.root / "data" / "oc"):
                self.assertEqual(path.stat().st_mode & 0o777, 0o700, path)
            self.assertEqual((self.root / "config" / state.SECRETS_FILE).stat().st_mode & 0o777,
                             0o600)
        from deployment.instance import inspect_instance
        instance = inspect_instance(self.root)
        self.assertEqual(instance["current_release_id"], "1.2.3-abcdefabcdef")
        self.assertTrue(instance["native"])

    def test_busy_preferred_port_is_replaced_once(self) -> None:
        import socket
        with socket.socket() as busy:
            busy.bind(("127.0.0.1", 0))
            busy.listen()
            port = busy.getsockname()[1]
            self.initialize(oc_port=port)
        placement = state.load_placement(self.root)
        self.assertNotEqual(placement.oc_port, port)
        self.initialize(oc_port=placement.oc_port + 1)
        self.assertEqual(state.load_placement(self.root).oc_port, placement.oc_port)

    def test_invalid_key_is_rejected(self) -> None:
        with self.assertRaises(state.NativeStateError):
            state.initialize(self.root, release_id="1.2.3-abcdefabcdef",
                             official_home="https://home.example.com",
                             handoff_public_key_b64=base64.b64encode(b"nope").decode())


class ServicesTest(_Directory):
    def test_environment_is_closed_and_consistent(self) -> None:
        self.initialize()
        placement = state.load_placement(self.root)
        with mock.patch.dict(os.environ, {"AWS_SECRET_ACCESS_KEY": "leak", "PYTHONPATH": "/x"}):
            specs = services.build_services(self.root, _bundle(self.base), placement,
                                            state.load_secrets(self.root), prefect_port=4555)
        names = [spec.name for spec in specs]
        self.assertEqual(names, ["oc-app", "prefect-server", "omnigent-server", "work-automation"])
        by_name = {spec.name: spec for spec in specs}
        for spec in specs:
            self.assertNotIn("AWS_SECRET_ACCESS_KEY", spec.environment)
            self.assertNotEqual(spec.environment.get("PYTHONPATH"), "/x")
            self.assertTrue(all(isinstance(v, str) for v in spec.environment.values()))
            for dependency in spec.depends_on:
                self.assertLess(names.index(dependency), names.index(spec.name))
        oc_app = by_name["oc-app"].environment
        omnigent = by_name["omnigent-server"].environment
        self.assertEqual(oc_app["OC_APP_HOST"], "127.0.0.1")
        self.assertEqual(oc_app["OC_OIDC_ISSUER"], omnigent["OMNIGENT_OIDC_ISSUER"])
        self.assertEqual(oc_app["OC_OMNIGENT_OIDC_CLIENT_SECRET"],
                         omnigent["OMNIGENT_OIDC_CLIENT_SECRET"])
        self.assertEqual(oc_app["OC_OMNIGENT_OIDC_REDIRECT_URI"],
                         omnigent["OMNIGENT_OIDC_REDIRECT_URI"])
        self.assertNotIn("KANBOARD_URL", oc_app)
        self.assertNotIn("OC_WORK_STORE", oc_app)  # native default is the Object DB
        self.assertIn("--database-uri", by_name["omnigent-server"].argv)
        uri = by_name["omnigent-server"].argv[by_name["omnigent-server"].argv.index("--database-uri") + 1]
        self.assertTrue(uri.startswith("sqlite:///"))
        self.assertTrue(by_name["prefect-server"].environment[
            "PREFECT_API_DATABASE_CONNECTION_URL"].startswith("sqlite+aiosqlite:///"))
        self.assertEqual(by_name["work-automation"].environment["PREFECT_API_URL"],
                         "http://127.0.0.1:4555/api")


_SERVER = """
import http.server, os, sys
port = int(sys.argv[1]); marker = sys.argv[2]
if os.path.exists(marker):
    os.remove(marker); sys.exit(3)
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", port), H).serve_forever()
"""


class SupervisorTest(_Directory):
    def _spec(self, name, port, *, depends=(), marker=None):
        script = self.base / "server.py"
        script.write_text(_SERVER)
        return ServiceSpec(
            name=name, argv=(sys.executable, str(script), str(port),
                             str(marker or self.base / f"{name}.never")),
            environment={**os.environ}, cwd=self.base,
            health_url=f"http://127.0.0.1:{port}/", depends_on=depends,
            start_timeout=20, stop_timeout=5,
        )

    def test_order_restart_and_stop(self) -> None:
        state_dir = self.base / "state"
        logs = self.base / "logs"
        state_dir.mkdir(mode=0o700)
        logs.mkdir()
        first, second = state.free_port(), state.free_port()
        crash_once = self.base / "crash-once"
        crash_once.write_text("x")
        supervisor = Supervisor(state_dir, logs, (
            self._spec("a", first),
            self._spec("b", second, depends=("a",), marker=crash_once),
        ))
        import threading
        worker = threading.Thread(target=supervisor.run)
        worker.start()
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                document = read_state(state_dir)
                if document and document["phase"] == "ready":
                    break
                time.sleep(0.3)
            self.assertEqual(document["phase"], "ready")
            self.assertEqual(document["services"]["b"]["restarts"], 1)
            self.assertTrue(is_running(state_dir))
        finally:
            (state_dir / STOP_FILE).write_text("stop")
            worker.join(timeout=60)
        self.assertFalse(worker.is_alive())
        self.assertEqual(read_state(state_dir)["phase"], "stopped")
        self.assertFalse(is_running(state_dir))
        self.assertIn("start b", (logs / "b.log").read_text())


class WebEdgeTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        (root / "assets").mkdir()
        (root / "index.html").write_text("<html>spa</html>")
        (root / "assets" / "a.js").write_text("1")
        (root / ".secret").write_text("no")
        from oc_app.hosts.service.web import WebEdge
        self.edge = WebEdge(root=root.resolve(), official_origin="https://home.example.com",
                            workbench_origin="http://127.0.0.1:6767")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def call(self, path, method="GET", headers=()):
        sent = []

        async def send(message):
            sent.append(message)

        scope = {"type": "http", "path": path, "method": method, "query_string": b"",
                 "headers": list(headers)}
        handled = asyncio.run(self.edge.try_handle(scope, None, send))
        if not handled:
            return None, scope
        start = sent[0]
        body = b"".join(message.get("body", b"") for message in sent[1:])
        return (start["status"], dict(start["headers"]), body), scope

    def test_static_and_route_contract(self) -> None:
        (status, headers, body), _ = self.call("/assets/a.js")
        self.assertEqual((status, body), (200, b"1"))
        self.assertIn(b"immutable", headers[b"cache-control"])
        self.assertIn(b"frame-src http://127.0.0.1:6767", headers[b"content-security-policy"])
        for path in ("/", "/cockpit", "/projects/x", "/../../etc/passwd", "/.secret"):
            (status, _, body), _ = self.call(path)
            self.assertEqual((status, body), (200, b"<html>spa</html>"), path)
        self.assertEqual(self.call("/assets/missing.js")[0][0], 404)
        self.assertEqual(self.call("/api/anything")[0][0], 404)
        self.assertEqual(self.call("/v1")[0][0], 404)
        self.assertEqual(self.call("/cockpit", method="POST")[0][0], 405)
        status, headers, _ = self.call("/account")[0]
        self.assertEqual((status, headers[b"location"]), (303, b"https://home.example.com/account"))

    def test_application_paths_pass_through_with_cookie_policy(self) -> None:
        cookie = [(b"cookie", b"oc_session=1"), (b"host", b"x")]
        result, scope = self.call("/v1/projects", headers=cookie)
        self.assertIsNone(result)
        self.assertIn((b"cookie", b"oc_session=1"), scope["headers"])
        result, scope = self.call("/mcp", method="POST", headers=cookie)
        self.assertIsNone(result)
        self.assertNotIn(b"cookie", [name for name, _ in scope["headers"]])
        result, scope = self.call("/oauth/authorize", headers=cookie)
        self.assertIsNone(result)
        self.assertIn((b"cookie", b"oc_session=1"), scope["headers"])
        result, scope = self.call("/oauth/token", method="POST", headers=cookie)
        self.assertIsNone(result)
        self.assertNotIn(b"cookie", [name for name, _ in scope["headers"]])


class LifecycleTest(_Directory):
    def test_backup_restore_round_trip(self) -> None:
        self.initialize()
        database = self.root / "data" / "oc" / "state"
        database.mkdir(parents=True, exist_ok=True)
        import sqlite3
        with sqlite3.connect(database / "oc.db") as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("CREATE TABLE t(v TEXT)")
            connection.execute("INSERT INTO t VALUES('before')")
        (self.root / "state" / "logs" / "oc-app.log").write_text("not carried")
        result = lifecycle.backup(self.root)
        archive = Path(result["archive"])
        with zipfile.ZipFile(archive) as bundle:
            names = set(bundle.namelist())
        self.assertIn("data/oc/state/oc.db", names)
        self.assertIn("config/native-secrets.json", names)
        self.assertNotIn("state/logs/oc-app.log", names)
        with sqlite3.connect(database / "oc.db") as connection:
            connection.execute("UPDATE t SET v='after'")
        restored = lifecycle.restore(self.root, archive=archive)
        self.assertTrue(restored["restored"])
        with sqlite3.connect(database / "oc.db") as connection:
            self.assertEqual(connection.execute("SELECT v FROM t").fetchone()[0], "before")
        self.assertEqual(state.load_placement(self.root).instance_id, result["instance_id"])
        self.assertTrue(Path(restored["previous_state"]).is_dir())

    def test_tampered_backup_is_rejected_without_change(self) -> None:
        self.initialize()
        archive = Path(lifecycle.backup(self.root)["archive"])
        evil = self.base / "evil.zip"
        with zipfile.ZipFile(archive) as source, zipfile.ZipFile(evil, "w") as target:
            manifest = json.loads(source.read("manifest.json"))
            manifest["files"].append({"path": "../escape", "sha256": "0", "bytes": 0})
            target.writestr("manifest.json", json.dumps(manifest))
        from deployment.native.control import NativeError
        with self.assertRaises(NativeError):
            lifecycle.restore(self.root, archive=evil)
        self.assertTrue(state.is_initialized(self.root))

    def test_uninstall_keeps_data_unless_asked(self) -> None:
        self.initialize()
        self.assertFalse(lifecycle.uninstall(self.root)["data_deleted"])
        self.assertTrue(state.is_initialized(self.root))
        self.assertTrue(lifecycle.uninstall(self.root, delete_data=True)["data_deleted"])
        self.assertFalse(self.root.exists())


class UpgradeBackupTest(_Directory):
    def test_pending_schema_change_is_backed_up_before_upgrade(self) -> None:
        from deployment.native import control
        self.initialize()
        (self.root / "state" / "native" / control.SQL_ACTIVATION_FILE).write_text("{}")
        calls = []

        def command(root, bundle, arguments, **kwargs):
            calls.append(arguments[-1])
            return {"status": "blocked"} if arguments[-1] == "check" else {"status": "ready"}

        with mock.patch.object(control, "_core_command", side_effect=command):
            control._activate_sql(self.root, _bundle(self.base))
        self.assertEqual(calls, ["check", "upgrade"])
        backups = list((self.root / "backups").glob("pre-update-*.zip"))
        self.assertEqual(len(backups), 1)
        calls.clear()

        def ready(root, bundle, arguments, **kwargs):
            calls.append(arguments[-1])
            return {"status": "ready"}

        with mock.patch.object(control, "_core_command", side_effect=ready):
            control._activate_sql(self.root, _bundle(self.base))
        self.assertEqual(calls, ["check", "upgrade"])
        self.assertEqual(len(list((self.root / "backups").glob("pre-update-*.zip"))), 1)


if __name__ == "__main__":
    unittest.main()
