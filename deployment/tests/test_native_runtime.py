"""Offline tests for the native (container-free) Personal runtime."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from contextlib import closing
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
        web_root=None, packaged=True,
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


class BundleEnvironmentTest(_Directory):
    def test_path_files_of_a_bundled_environment_are_honoured(self) -> None:
        # pywin32 is importable only through the directories its .pth names,
        # and PYTHONPATH entries are not site directories.
        from deployment.native.bundle import _python_environment, site_paths

        product = self.base / "product"
        environment = self.base / "envs" / "core"
        for directory in (product, environment / "win32" / "lib", environment / "elsewhere"):
            directory.mkdir(parents=True)
        (environment / "pywin32.pth").write_text(
            "# .pth file for the PyWin32 extensions\nwin32\nwin32\\lib\npythonwin\n"
            "import pywin32_bootstrap\n", encoding="utf-8")
        (environment / "other.pth").write_text("import os; os.environ['X'] = '1'\n", encoding="utf-8")
        self.assertEqual(site_paths(environment),
                         [environment, environment / "win32", environment / "win32" / "lib"])
        self.assertEqual(site_paths(product), [product])
        bundled = _python_environment((product, environment))
        self.assertEqual(bundled["PYTHONSAFEPATH"], "1")
        self.assertEqual(
            bundled["PYTHONPATH"].split(os.pathsep),
            [str(product), str(environment), str(environment / "win32"),
             str(environment / "win32" / "lib")])

    def test_bundled_modules_cannot_be_shadowed_by_the_launch_directory(self) -> None:
        from deployment.native.bundle import _python_environment

        trusted = self.base / "trusted"
        launch = self.base / "untrusted-working-directory"
        trusted.mkdir()
        launch.mkdir()
        (trusted / "oc_safe_path_probe.py").write_text("print('signed-runtime')\n", encoding="utf-8")
        (launch / "oc_safe_path_probe.py").write_text("print('working-directory')\n", encoding="utf-8")
        environment = {**os.environ, **_python_environment((trusted,))}
        completed = subprocess.run(
            [sys.executable, "-s", "-m", "oc_safe_path_probe"], cwd=launch,
            env=environment, capture_output=True, text=True, check=True,
        )
        self.assertEqual(completed.stdout.strip(), "signed-runtime")


class StateTest(_Directory):
    def test_initialize_is_idempotent_and_owner_private(self) -> None:
        first = self.initialize()
        placement = state.load_placement(self.root)
        self.assertEqual(first["origin"], placement.origin)
        secrets_before = state.load_secrets(self.root)
        second = self.initialize()
        self.assertEqual(second["instance_id"], first["instance_id"])
        self.assertFalse(second["secrets_created"])
        self.assertEqual(state.load_secrets(self.root), secrets_before)
        self.assertEqual(set(secrets_before), set(state.SECRET_NAMES))
        if os.name != "nt":
            private_directories = (
                self.root,
                self.root / "config",
                *(self.root / relative for relative in state.DATA_DIRECTORIES),
            )
            for path in private_directories:
                self.assertEqual(path.stat().st_mode & 0o777, 0o700, path)
            self.assertEqual((self.root / "config" / state.SECRETS_FILE).stat().st_mode & 0o777,
                             0o600)
        from deployment.instance import inspect_instance
        instance = inspect_instance(self.root)
        self.assertEqual(instance["current_release_id"], "1.2.3-abcdefabcdef")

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

    def test_upgrade_recreates_new_runtime_directories_privately(self) -> None:
        self.initialize()
        added = self.root / "data" / "edge"
        added.rmdir()
        state.ensure_runtime_directories(self.root)
        self.assertTrue(added.is_dir())
        if os.name != "nt":
            self.assertEqual(added.stat().st_mode & 0o777, 0o700)

    @unittest.skipIf(os.name == "nt", "POSIX modes are not the Windows trust boundary")
    def test_upgrade_restricts_but_never_follows_runtime_directory(self) -> None:
        self.initialize()
        results = self.root / "data" / "edge"
        os.chmod(results, 0o755)
        state.ensure_runtime_directories(self.root)
        self.assertEqual(results.stat().st_mode & 0o777, 0o700)

        results.rmdir()
        results.symlink_to(self.root / "data" / "oc", target_is_directory=True)
        with self.assertRaises(state.NativeStateError):
            state.ensure_runtime_directories(self.root)

    def _earlier_placement(self, schema: str, **fields) -> Path:
        """Rewrite the placement as an earlier runtime stored it."""
        path = self.root / "config" / state.CONFIG_FILE
        document = {key: value for key, value in json.loads(path.read_text()).items()
                    if key not in {"edge_bind_address", "public_workbench_host"}}
        document.update(schema=schema, workbench_port=6767, **fields)
        if schema == state.CONFIG_SCHEMA_V3:
            document.setdefault("edge_bind_address", None)
        state.write_private_json(path, document)
        return path

    def test_earlier_placements_load_without_their_workbench_fields(self) -> None:
        self.initialize(public_host="oc.example.com")
        for schema, extra in ((state.CONFIG_SCHEMA_V1, {}),
                              (state.CONFIG_SCHEMA_V2, {"public_workbench_host": "studio.example.com"}),
                              (state.CONFIG_SCHEMA_V3, {"public_workbench_host": None})):
            path = self._earlier_placement(schema, **extra)
            placement = state.load_placement(self.root)
            self.assertEqual(placement.public_host, "oc.example.com", schema)
            self.assertIsNone(placement.edge_bind_address, schema)
            self.assertFalse(hasattr(placement, "workbench_port"))
            # Loading never rewrites the file.
            self.assertEqual(json.loads(path.read_text())["schema"], schema)

    def test_earlier_placement_is_rewritten_only_when_the_address_changes(self) -> None:
        self.initialize(public_host="oc.example.com")
        path = self._earlier_placement(state.CONFIG_SCHEMA_V3, public_workbench_host=None)
        state.set_public_host(self.root, "oc.example.com")
        self.assertEqual(json.loads(path.read_text())["schema"], state.CONFIG_SCHEMA_V3)
        state.set_public_host(self.root, "new.example.com")
        document = json.loads(path.read_text())
        self.assertEqual(document["schema"], state.CONFIG_SCHEMA)
        self.assertNotIn("workbench_port", document)
        self.assertNotIn("public_workbench_host", document)

    def test_earlier_placement_with_an_invalid_retired_port_is_rejected(self) -> None:
        self.initialize()
        path = self._earlier_placement(state.CONFIG_SCHEMA_V3, public_workbench_host=None)
        document = json.loads(path.read_text())
        document["workbench_port"] = 80
        state.write_private_json(path, document)
        with self.assertRaises(state.NativeStateError):
            state.load_placement(self.root)

    def test_invalid_key_is_rejected(self) -> None:
        with self.assertRaises(state.NativeStateError):
            state.initialize(self.root, release_id="1.2.3-abcdefabcdef",
                             official_home="https://home.example.com",
                             handoff_public_key_b64=base64.b64encode(b"nope").decode())


class ServicesTest(_Directory):
    def test_environment_is_closed_and_consistent(self) -> None:
        self.initialize()
        placement = state.load_placement(self.root)
        with mock.patch.dict(os.environ, {"AWS_SECRET_ACCESS_KEY": "leak", "PYTHONPATH": "/x",
                                          "OC_SERVER_UPDATE_ROOT": "/var/lib/contextoctopus/update"}):
            specs = services.build_services(self.root, _bundle(self.base), placement,
                                            state.load_secrets(self.root))
        names = [spec.name for spec in specs]
        self.assertEqual(names, ["oc-app", "storage-health"])
        by_name = {spec.name: spec for spec in specs}
        for spec in specs:
            self.assertNotIn("AWS_SECRET_ACCESS_KEY", spec.environment)
            self.assertNotEqual(spec.environment.get("PYTHONPATH"), "/x")
            self.assertTrue(all(isinstance(v, str) for v in spec.environment.values()))
            for dependency in spec.depends_on:
                self.assertLess(names.index(dependency), names.index(spec.name))
        oc_app = by_name["oc-app"].environment
        health = by_name["storage-health"]
        self.assertEqual(health.depends_on, ("oc-app",))
        self.assertEqual(health.argv[1:4], ("-s", "-m", "storage.health_worker"))
        self.assertEqual(health.environment["OC_STORAGE_ROOT"], oc_app["OC_STORAGE_ROOT"])
        self.assertEqual(oc_app["OC_APP_HOST"], "127.0.0.1")
        self.assertEqual(oc_app["OC_IDENTITY_ISSUER"], "https://api.workos.com")
        self.assertEqual(oc_app["OC_SERVER_UPDATE_ROOT"], "/var/lib/contextoctopus/update")
        self.assertNotIn("KANBOARD_URL", oc_app)
        self.assertNotIn("OC_WORK_STORE", oc_app)  # native default is the Object DB
        # No Agent runtime or automation engine is configured or reachable.
        for name in oc_app:
            self.assertFalse(name.startswith(("OC_OMNIGENT", "PREFECT_", "OC_AUTOMATION",
                                              "OC_OIDC", "OC_HANDS_PROVIDER")), name)
        self.assertNotIn("OC_APP_TOKEN_VERIFIER", oc_app)

    def test_a_secret_added_by_a_newer_runtime_is_backfilled_once(self) -> None:
        self.initialize()
        path = self.root / "config" / state.SECRETS_FILE
        before = state.load_secrets(self.root)
        document = json.loads(path.read_text())
        # An Instance from an older runtime: it held only a since-retired secret.
        document["environment"] = {"OC_IDENTITY_ASSERTION_SECRET": "r" * 64}
        path.write_text(json.dumps(document))
        os.chmod(path, 0o600)
        after = state.load_secrets(self.root)
        self.assertGreaterEqual(len(after["OC_ACCOUNT_SESSION_SECRET"]), 48)
        self.assertNotEqual(after["OC_ACCOUNT_SESSION_SECRET"],
                            before["OC_ACCOUNT_SESSION_SECRET"])
        self.assertEqual(state.load_secrets(self.root), after)  # stable afterwards
        document["environment"]["UNKNOWN"] = "x" * 60
        path.write_text(json.dumps(document))
        os.chmod(path, 0o600)
        with self.assertRaises(state.NativeStateError):
            state.load_secrets(self.root)

    def test_retired_secrets_stay_on_disk_and_are_never_served(self) -> None:
        self.initialize()
        path = self.root / "config" / state.SECRETS_FILE
        document = json.loads(path.read_text())
        retired = {name: "r" * 64 for name in state.RETIRED_SECRET_NAMES}
        document["environment"].update(retired)
        path.write_text(json.dumps(document))
        os.chmod(path, 0o600)
        served = state.load_secrets(self.root)
        self.assertEqual(set(served), set(state.SECRET_NAMES))
        stored = json.loads(path.read_text())["environment"]
        self.assertEqual({name: stored[name] for name in retired}, retired)

    def test_only_retired_secrets_get_current_ones_backfilled(self) -> None:
        self.initialize()
        path = self.root / "config" / state.SECRETS_FILE
        retired = {name: "r" * 64 for name in state.RETIRED_SECRET_NAMES}
        path.write_text(json.dumps({"schema": state.SECRETS_SCHEMA,
                                    "environment": retired}))
        os.chmod(path, 0o600)
        served = state.load_secrets(self.root)
        self.assertGreaterEqual(len(served["OC_ACCOUNT_SESSION_SECRET"]), 48)
        self.assertEqual(set(served), set(state.SECRET_NAMES))
        stored = json.loads(path.read_text())["environment"]
        self.assertTrue(set(retired) <= set(stored))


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

    def test_interrupt_stops_cleanly_and_is_told_apart_from_a_stop(self) -> None:
        state_dir = self.base / "state"
        logs = self.base / "logs"
        state_dir.mkdir(mode=0o700)
        logs.mkdir()
        flag = self.base / "reconfigure"

        def ready_then_flagged() -> bool:
            document = read_state(state_dir)
            return bool(document and document["phase"] == "ready" and flag.exists())

        supervisor = Supervisor(state_dir, logs, (self._spec("a", state.free_port()),),
                                interrupt=ready_then_flagged)
        import threading
        codes: list[int] = []
        worker = threading.Thread(target=lambda: codes.append(supervisor.run()))
        worker.start()
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                document = read_state(state_dir)
                if document and document["phase"] == "ready":
                    break
                time.sleep(0.3)
            flag.write_text("x")
        finally:
            worker.join(timeout=60)
            if worker.is_alive():
                (state_dir / STOP_FILE).write_text("stop")
                worker.join(timeout=60)
        self.assertEqual(codes, [0])
        self.assertTrue(supervisor.interrupted)
        self.assertFalse(supervisor.stop_requested)
        self.assertEqual(read_state(state_dir)["phase"], "stopped")
        self.assertFalse(is_running(state_dir))


class WebEdgeTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        (root / "assets").mkdir()
        (root / "index.html").write_text("<html>spa</html>")
        (root / "assets" / "a.js").write_text("1")
        (root / ".secret").write_text("no")
        from oc_app.hosts.service.web import WebEdge
        self.edge = WebEdge(root=root.resolve(), official_origin="https://home.example.com")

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
        self.assertNotIn(b"frame-src", headers[b"content-security-policy"])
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
        with closing(sqlite3.connect(database / "oc.db")) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("CREATE TABLE t(v TEXT)")
            connection.execute("INSERT INTO t VALUES('before')")
            connection.commit()
        (self.root / "state" / "logs" / "oc-app.log").write_text("not carried")
        graph_runtime = database / "graph" / "runtime"
        graph_runtime.mkdir(parents=True)
        (graph_runtime / "writer.lock").write_text("live single-writer lock")
        result = lifecycle.backup(self.root)
        archive = Path(result["archive"])
        with zipfile.ZipFile(archive) as bundle:
            names = set(bundle.namelist())
        self.assertIn("data/oc/state/oc.db", names)
        self.assertIn("config/native-secrets.json", names)
        self.assertNotIn("state/logs/oc-app.log", names)
        self.assertNotIn("data/oc/state/graph/runtime/writer.lock", names)
        with closing(sqlite3.connect(database / "oc.db")) as connection:
            connection.execute("UPDATE t SET v='after'")
            connection.commit()
        restored = lifecycle.restore(self.root, archive=archive)
        self.assertTrue(restored["restored"])
        with closing(sqlite3.connect(database / "oc.db")) as connection:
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


PUBLIC_IP = "93.184.216.34"


class PrivateCloudPlacementTest(_Directory):
    def cloud_bundle(self):
        from dataclasses import replace
        edge = self.base / "caddy"
        edge.write_text("#!/bin/sh\n")
        return replace(_bundle(self.base), edge_binary=edge)

    def test_public_host_validation(self) -> None:
        self.assertEqual(state.normalize_public_host(" OC.Example.com. "), "oc.example.com")
        self.assertEqual(state.normalize_public_host(PUBLIC_IP), PUBLIC_IP)
        for bad in ("", "127.0.0.1", "10.0.0.5", "192.168.1.2", "https://oc.example.com",
                    "oc.example.com:443", "localhost", "server", "box.local", "::1", "a b.com"):
            with self.assertRaises(state.NativeStateError, msg=bad):
                state.normalize_public_host(bad)
        self.assertEqual(state.normalize_edge_bind_address("10.0.0.4"), "10.0.0.4")
        for bad in ("", "localhost", "0.0.0.0", "127.0.0.1", "169.254.1.2", "::1"):
            with self.assertRaises(state.NativeStateError, msg=bad):
                state.normalize_edge_bind_address(bad)

    def test_services_follow_the_public_address(self) -> None:
        self.initialize(public_host=PUBLIC_IP, edge_bind_address="10.0.0.4")
        placement = state.load_placement(self.root)
        self.assertEqual((placement.origin, placement.target),
                         (f"https://{PUBLIC_IP}", "private-cloud"))
        self.assertEqual(placement.edge_bind_address, "10.0.0.4")
        from deployment.instance import inspect_instance
        self.assertEqual(inspect_instance(self.root)["target"], "private-cloud")
        specs = services.build_services(self.root, self.cloud_bundle(), placement,
                                        state.load_secrets(self.root))
        by_name = {spec.name: spec for spec in specs}
        self.assertEqual(list(by_name), ["oc-app", "storage-health", "edge"])
        self.assertEqual(by_name["edge"].depends_on, ("oc-app",))
        oc_app = by_name["oc-app"].environment
        self.assertEqual(oc_app["OC_APP_HOST"], "127.0.0.1")  # only the edge is public
        self.assertEqual(oc_app["OC_PRIVATE_PUBLIC_ORIGIN"], f"https://{PUBLIC_IP}")
        self.assertEqual(oc_app["OC_COOKIE_SECURE"], "1")
        self.assertEqual(oc_app["OC_WEB_TRUSTED_PROXY"], "1")
        self.assertIn(PUBLIC_IP, oc_app["OC_APP_ALLOWED_HOSTS"].split(","))
        self.assertEqual(oc_app["OC_APP_AUTH_RESOURCE"], f"https://{PUBLIC_IP}/mcp")
        with self.assertRaises(RuntimeError):  # a desktop bundle has no edge
            services.build_services(self.root, _bundle(self.base), placement,
                                    state.load_secrets(self.root))

    def test_edge_config_for_ip_and_domain(self) -> None:
        self.initialize(public_host=PUBLIC_IP, edge_bind_address="10.0.0.4")
        text = services.render_edge_config(self.root, state.load_placement(self.root))
        self.assertIn(f"https://{PUBLIC_IP} {{", text)
        self.assertNotIn(":8443", text)
        self.assertEqual(text.count("profile shortlived"), 1)
        self.assertIn("admin off", text)
        self.assertEqual(text.count("\tbind 10.0.0.4"), 1)
        placement = state.load_placement(self.root)
        self.assertEqual(text.count("reverse_proxy"), 1)
        self.assertIn(f"reverse_proxy 127.0.0.1:{placement.oc_port}", text)
        updated = state.set_public_host(self.root, "oc.example.com")
        text = services.render_edge_config(self.root, updated)
        self.assertIn("https://oc.example.com {", text)
        self.assertNotIn("shortlived", text)  # a DNS name uses default automatic HTTPS

    def test_bind_address_needs_a_public_host(self) -> None:
        with self.assertRaises(state.NativeStateError):
            state.initialize(self.base / "bad-bind" / "instance",
                             release_id="1.2.3-abcdefabcdef",
                             official_home="https://home.example.com",
                             handoff_public_key_b64=_public_key(),
                             edge_bind_address="10.0.0.4")

    def test_address_can_move_between_local_ip_and_domain(self) -> None:
        from deployment.instance import inspect_instance
        from deployment.native import control
        self.initialize()
        self.assertEqual(state.load_placement(self.root).origin[:17], "http://127.0.0.1:")
        bundle = self.cloud_bundle()
        changed = control.set_address(
            self.root, PUBLIC_IP, bundle=bundle, edge_bind_address="10.0.0.4")
        self.assertEqual((changed["origin"], changed["changed"], changed["placement"]),
                         (f"https://{PUBLIC_IP}", True, "private-cloud"))
        self.assertEqual(inspect_instance(self.root)["target"], "private-cloud")
        self.assertEqual(state.load_placement(self.root).edge_bind_address, "10.0.0.4")
        again = control.set_address(self.root, PUBLIC_IP, bundle=bundle)
        self.assertFalse(again["changed"])
        self.assertEqual(state.load_placement(self.root).edge_bind_address, "10.0.0.4")
        local = control.set_address(self.root, None, bundle=bundle)
        self.assertEqual(local["placement"], "local")
        self.assertIsNone(state.load_placement(self.root).edge_bind_address)
        self.assertEqual(inspect_instance(self.root)["target"], "local")
        with self.assertRaises(control.NativeError) as raised:
            control.set_address(self.root, "10.1.2.3", bundle=bundle)
        self.assertEqual(raised.exception.code, "address_invalid")
        with self.assertRaises(control.NativeError) as raised:
            control.set_address(self.root, PUBLIC_IP, bundle=_bundle(self.base))
        self.assertEqual(raised.exception.code, "edge_unavailable")

    def test_address_request_from_the_running_product(self) -> None:
        from deployment.native import control
        self.initialize()
        self.assertEqual(control.address_info(self.root)["placement"], "local")
        with self.assertRaises(control.NativeError) as raised:
            control.request_address_change(self.root, "oc.example.com")
        self.assertEqual(raised.exception.code, "local_only")

        control.set_address(self.root, PUBLIC_IP, bundle=self.cloud_bundle())
        info = control.address_info(self.root)
        self.assertEqual((info["placement"], info["address_kind"], info["origin"],
                          info["pending_host"], info["certificate"]),
                         ("private-cloud", "ip", f"https://{PUBLIC_IP}", None, None))

        def code(host, **kwargs):
            with self.assertRaises(control.NativeError) as raised:
                control.request_address_change(self.root, host, **kwargs)
            return raised.exception.code

        self.assertEqual(code("10.0.0.8"), "address_invalid")
        self.assertEqual(code("oc.example.com", resolve=lambda _: ()), "address_unresolved")
        self.assertEqual(code("oc.example.com", resolve=lambda _: ("1.1.1.1",)),
                         "address_mismatch")
        self.assertFalse(control.request_address_change(self.root, PUBLIC_IP)["changed"])
        self.assertFalse((self.root / "state" / "native" / control.ADDRESS_REQUEST_FILE).exists())

        # While the unit runs, the request is only recorded; the supervisor applies it.
        with mock.patch.object(control, "is_running", return_value=True):
            asked = control.request_address_change(
                self.root, "OC.Example.com", resolve=lambda _: (PUBLIC_IP,))
        self.assertEqual((asked["changed"], asked["pending_host"], asked["public_host"]),
                         (True, "oc.example.com", PUBLIC_IP))
        control._apply_address_request(self.root)
        applied = control.address_info(self.root)
        self.assertEqual((applied["public_host"], applied["address_kind"],
                          applied["pending_host"], applied["last_change"]["applied"],
                          applied["last_change"]["previous_origin"]),
                         ("oc.example.com", "domain", None, True, f"https://{PUBLIC_IP}"))

        # A stopped unit is changed at once; a detour is allowed when acknowledged.
        moved = control.request_address_change(
            self.root, PUBLIC_IP, resolve=lambda _: ())
        self.assertEqual((moved["changed"], moved["public_host"]), (True, PUBLIC_IP))
        forced = control.request_address_change(
            self.root, "oc.example.com", resolve=lambda _: ("1.1.1.1",),
            acknowledge_mismatch=True)
        self.assertEqual(forced["public_host"], "oc.example.com")

    def test_running_unit_restarts_itself_on_the_requested_address(self) -> None:
        from deployment.native import control
        self.initialize(public_host=PUBLIC_IP)
        bundle = self.cloud_bundle()
        request = self.root / "state" / "native" / control.ADDRESS_REQUEST_FILE
        runs: list[str] = []

        class FakeSupervisor:
            def __init__(self, state_dir, log_dir, specs, *, prepare, interrupt):
                self.specs = specs
                self.interrupt = interrupt
                self.interrupted = False
                self.stop_requested = False

            def run(self) -> int:
                oc_app = next(spec for spec in self.specs if spec.name == "oc-app")
                runs.append(oc_app.environment["OC_APP_PUBLIC_URL"])
                if len(runs) == 1:
                    request.write_text(json.dumps({"public_host": "oc.example.com"}))
                    self.interrupted = self.interrupt()
                return 0

        with mock.patch.object(control, "Supervisor", FakeSupervisor), \
                mock.patch.object(state, "port_available", return_value=True):
            self.assertEqual(control.run(self.root, bundle=bundle), 0)
        self.assertEqual(runs, [f"https://{PUBLIC_IP}", "https://oc.example.com"])
        self.assertFalse(request.exists())
        self.assertIn("https://oc.example.com {",
                      services.edge_config_path(self.root).read_text())

    def test_certificate_status_reads_the_edge_store(self) -> None:
        import datetime
        from cryptography import x509
        from deployment.native import control
        self.initialize(public_host=PUBLIC_IP)
        self.assertIsNone(control.certificate_status(self.root, PUBLIC_IP))
        key = Ed25519PrivateKey.generate()
        now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
        name = x509.Name([x509.NameAttribute(x509.NameOID.ORGANIZATION_NAME, "Test CA"),
                          x509.NameAttribute(x509.NameOID.COMMON_NAME, "T1")])
        certificate = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                       .public_key(key.public_key()).serial_number(7)
                       .not_valid_before(now - datetime.timedelta(days=1))
                       .not_valid_after(now + datetime.timedelta(days=5))
                       .sign(key, None))
        folder = (self.root / "data" / "edge" / "certificates" / "certificates"
                  / "acme-v02.api.letsencrypt.org-directory" / PUBLIC_IP)
        folder.mkdir(parents=True)
        (folder / f"{PUBLIC_IP}.crt").write_bytes(
            certificate.public_bytes(serialization.Encoding.PEM))
        (folder / f"{PUBLIC_IP}.key").write_text("never read")
        found = control.certificate_status(self.root, PUBLIC_IP)
        self.assertEqual(found, {
            "not_after": (now + datetime.timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "issuer": "Test CA T1", "valid": True})
        self.assertEqual(control.address_info(self.root)["certificate"], found)


class SignInRateLimitTest(unittest.TestCase):
    def test_only_behind_the_edge_and_only_sign_in_paths(self) -> None:
        from oc_app.hosts.service.ratelimit import SignInRateLimit
        self.assertIsNone(SignInRateLimit.from_environment({}))
        now = [0.0]
        limit = SignInRateLimit.from_environment({"OC_WEB_TRUSTED_PROXY": "1"})
        limit.clock = lambda: now[0]

        def scope(path, forwarded, peer="127.0.0.1"):
            return {"path": path, "client": (peer, 1),
                    "headers": [(b"x-forwarded-for", forwarded.encode())]}

        attacker = scope("/oauth/token", "1.1.1.1, 5.6.7.8")  # the edge appends the real peer
        self.assertTrue(all(limit.retry_after(attacker) is None for _ in range(30)))
        self.assertIsNotNone(limit.retry_after(attacker))
        self.assertIsNone(limit.retry_after(scope("/oauth/token", "9.9.9.9")))
        self.assertIsNone(limit.retry_after(scope("/v1/projects", "5.6.7.8")))
        # A direct (non-loopback) peer cannot pick its own identity.
        direct = scope("/oauth/token", "5.6.7.8", peer="8.8.4.4")
        self.assertIsNone(limit.retry_after(direct))
        now[0] = 120.0
        self.assertIsNone(limit.retry_after(attacker))


class OfficialHomePairingPlacementTest(_Directory):
    def _pair(self, *, public: bool) -> list[tuple[str, dict]]:
        from deployment.instance import STATUS_SCHEMA, inspect_instance
        from deployment.pairing import ensure_instance_identity, pair_instance

        self.initialize(public_host="oc.example.com" if public else None,
                        edge_bind_address="10.0.0.4" if public else None)
        instance = inspect_instance(self.root)
        identity = ensure_instance_identity(self.root)
        current = {
            "schema": STATUS_SCHEMA,
            "ready": True,
            "instance_id": instance["instance_id"],
            "release_id": instance["current_release_id"],
            "version": "1.2.3",
        }
        calls: list[tuple[str, dict]] = []

        def post(url, body):
            calls.append((url, body))
            if url.endswith("/registration-challenges"):
                return {
                    "challenge_id": "challenge_12345678",
                    "nonce": "n" * 32,
                    "instance_id": instance["instance_id"],
                    "public_key_thumbprint": identity["public_key_thumbprint"],
                    "expires_at": "2099-01-01T00:00:00Z",
                }
            return {
                "claim_id": "claim_123456789",
                "claim_secret": "claim1." + "s" * 32,
                "human_code": "2222-3333",
                "claim_path": "/account#claim=2222-3333",
                "expires_at": "2099-01-01T00:15:00Z",
            }

        pair_instance(
            self.root,
            "https://home.example.com",
            current,
            instance_name="My OC",
            cockpit_url=("https://oc.example.com/cockpit" if public else "/cockpit"),
            post=post,
        )
        return calls

    def test_private_cloud_is_an_owner_managed_existing_server(self) -> None:
        calls = self._pair(public=True)
        self.assertEqual(calls[1][1]["placement"], "existing_server")
        self.assertEqual(calls[1][1]["cockpit_path"], "https://oc.example.com/cockpit")

    def test_loopback_runtime_is_a_local_install(self) -> None:
        calls = self._pair(public=False)
        self.assertEqual(calls[1][1]["placement"], "local")
        self.assertEqual(calls[1][1]["cockpit_path"], "/cockpit")


class NativeOwnerProvisioningTest(_Directory):
    def test_protected_account_cli_uses_explicit_utf8_entry_point(self) -> None:
        from deployment.instance import STATUS_SCHEMA, inspect_instance
        from deployment.native import control

        initialized = self.initialize()
        instance = inspect_instance(self.root)
        status = {
            "schema": STATUS_SCHEMA,
            "installed": True,
            "live": True,
            "ready": True,
            "instance_id": instance["instance_id"],
            "release_id": instance["current_release_id"],
        }
        completed = subprocess.CompletedProcess([], 0, "✓ {}\n", "")
        with mock.patch("deployment.native.control.subprocess.run", return_value=completed) as run:
            result = control.native_owner_identity(
                self.root,
                initialized["origin"],
                status,
                user_id="owner-one",
                email="owner@example.com",
                display_name="Owner",
                apply=True,
                bundle=_bundle(self.base),
            )
        command = run.call_args.args[0]
        self.assertEqual(command[1:3], ["-s", "-c"])
        self.assertIn("users import _main", command[3])
        self.assertNotIn("-m", command)
        self.assertEqual(run.call_args.kwargs["encoding"], "utf-8")
        self.assertEqual(run.call_args.kwargs["errors"], "replace")
        self.assertEqual(result["owner_id"], "owner-one")
        self.assertFalse(result["local_password_created"])


class _FakeSystem:
    def __init__(self, base: Path, runtime: Path):
        from deployment.native import server
        self.install_root = base / "opt"
        self.data_root = base / "var"
        self.unit_path = base / "unit.service"
        self.command_path = base / "contextoctopus"
        self.update_unit_path = base / "update.service"
        self.update_timer_path = base / "update.timer"
        self.update_path_unit_path = base / "update.path"
        self.service_user = "contextoctopus"
        self.install_root.mkdir()
        self.calls: list[list[str]] = []
        self.printed: list[str] = []
        self.ready_after = 0
        self.owner_states = ["waiting_for_owner", "ready_for_login"]
        self.fail_release: str | None = None
        self.runtime = runtime
        self._server = server

    instance = property(lambda self: self.data_root / "instance")
    current = property(lambda self: self.install_root / "current")
    runtimes = property(lambda self: self.install_root / "runtime")
    update_state = property(lambda self: self.data_root / "update")
    update_requests = property(lambda self: self.update_state / "requests")
    update_request = property(lambda self: self.update_requests / "check")
    update_status = property(lambda self: self.update_state / "status.json")

    def out(self, text): self.printed.append(text)
    def is_root(self): return True
    def which(self, name): return "/bin/" + name
    def prompt(self, question): self.printed.append(question); return ""
    def interface_address(self): return "10.0.0.4"
    def fetch_text(self, url, timeout=5.0): return PUBLIC_IP
    def write(self, path, text, mode): path.write_text(text)

    def run(self, argv, *, timeout=120.0, check=True, input_text=None):
        import subprocess
        self.calls.append(list(argv))
        failed_reconcile = getattr(self, "fail_reconcile_release", None)
        if (argv[0] == "env" and "reconcile-integration" in argv
                and failed_reconcile is not None and failed_reconcile in " ".join(argv)):
            raise self._server.ServerError("command_failed", "target reconcile failed")
        out = ""
        if argv[0] == "runuser":
            command = argv[argv.index("deployment.native") + 1]
            if command == "create":
                (self.instance / "config").mkdir(parents=True, exist_ok=True)
                (self.instance / "config" / "native.json").write_text("{}")
                out = json.dumps({"ok": True})
            elif command == "status":
                release = Path(os.readlink(self.current)).name
                ready = release != self.fail_release
                out = json.dumps({"ok": True, "ready": ready, "phase": "ready" if ready else "failed",
                                  "origin": f"https://{PUBLIC_IP}"})
            elif command == "owner-continue":
                state_name = self.owner_states.pop(0) if len(self.owner_states) > 1 else self.owner_states[0]
                self.owner_checks = getattr(self, "owner_checks", 0) + 1
                if getattr(self, "interrupt_owner", False):
                    raise KeyboardInterrupt
                out = json.dumps({"ok": True, "state": state_name,
                                  "securityCode": "0123456789abcdef",
                                  "verificationUrl": (self.claim_urls.pop(0) if getattr(self, "claim_urls", None)
                                                      else "https://home.example/account#claim=2222-3333"),
                                  "loginUrl": f"https://{PUBLIC_IP}/v1/auth/start"})
            else:
                out = json.dumps({"ok": True, "changed": True, "origin": "https://oc.example.com"})
        return subprocess.CompletedProcess(argv, 1 if argv[:2] == ["id", "-u"] else 0, out, "")


def _fake_runtime(base: Path, release_id: str, *, target_reconcile: bool = False) -> Path:
    runtime = base / "opt-src" / release_id
    for part in ("python/bin", "product", "envs/core", "edge"):
        (runtime / part).mkdir(parents=True)
    for file in ("python/bin/python3", "product/product-files-native.json", "edge/caddy"):
        (runtime / file).write_text("")
    os.chmod(runtime / "python/bin/python3", 0o755)
    os.chmod(runtime / "edge/caddy", 0o755)
    manifest = {"schema": "contextoctopus.native-bundle/1", "release_id": release_id}
    if target_reconcile:
        manifest["server_integration"] = "target-reconcile-v1"
    (runtime / "runtime.json").write_text(json.dumps(manifest))
    return runtime


@unittest.skipIf(os.name == "nt", "the server placement is Linux-only")
class ServerFinishSetupTest(_Directory):
    """The account step waits by itself, survives an expired link, and can be left and resumed."""

    def setUp(self) -> None:
        super().setUp()
        from deployment.native import server
        self.server = server
        self.system = _FakeSystem(self.base, _fake_runtime(self.base, "1.0.0-aaaaaaaaaaaa"))
        self.system.current.symlink_to(self.system.runtime)

    def test_a_replaced_claim_link_is_announced_once_and_the_wait_continues(self) -> None:
        self.system.owner_states = ["waiting_for_owner"] * 3 + ["ready_for_login"]
        self.system.claim_urls = ["https://home.example/account#claim=2222-3333"] * 2 + [
            "https://home.example/account#claim=4444-5555"] * 2
        result = self.server.finish_setup(self.system, wait=True, sleep=lambda seconds: None)
        self.assertEqual(result["state"], "ready_for_login")
        text = "\n".join(self.system.printed)
        self.assertEqual(text.count("claim=2222-3333"), 1)
        self.assertEqual(text.count("claim=4444-5555"), 1)
        self.assertIn("上一个链接已过期", text)
        self.assertEqual(self.system.owner_checks, 4)

    def test_a_timeout_leaves_a_resumable_state_and_a_second_run_finishes(self) -> None:
        self.system.owner_states = ["waiting_for_owner", "waiting_for_owner", "ready_for_login"]
        waiting = self.server.finish_setup(self.system, wait=True, timeout=0, sleep=lambda seconds: None)
        self.assertEqual(waiting["state"], "waiting_for_owner")
        self.assertIn("contextoctopus finish-setup", "\n".join(self.system.printed))
        # Running it again resumes the same step: no install, no new Instance.
        self.system.calls.clear()
        done = self.server.finish_setup(self.system, wait=True, sleep=lambda seconds: None)
        self.assertEqual(done["state"], "ready_for_login")
        self.assertTrue(all("create" not in call for call in self.system.calls))

    def test_leaving_the_terminal_is_a_clean_exit(self) -> None:
        self.system.interrupt_owner = True
        self.assertEqual(self.server.main(["finish-setup"], system=self.system), 130)
        self.assertIn("contextoctopus finish-setup", "\n".join(self.system.printed))


@unittest.skipIf(os.name == "nt", "the server placement is Linux-only")
class ServerInstallTest(_Directory):
    def setUp(self) -> None:
        super().setUp()
        from deployment.native import server
        self.server = server
        self.runtime = _fake_runtime(self.base, "1.0.0-aaaaaaaaaaaa")
        self.system = _FakeSystem(self.base, self.runtime)
        self._sleep = mock.patch.object(server.time, "sleep", lambda seconds: None)
        self._sleep.start()
        self.addCleanup(self._sleep.stop)

    def commands(self):
        return [" ".join(call[:3]) if call[0] != "runuser" else
                "instance " + call[call.index("deployment.native") + 1] for call in self.system.calls]

    def test_install_detects_address_starts_service_and_walks_the_claim(self) -> None:
        result = self.server.install(self.system, self.runtime, None)
        self.assertEqual(result["state"], "ready_for_login")
        create = next(call for call in self.system.calls if "create" in call)
        self.assertEqual(create[create.index("--public-host") + 1], PUBLIC_IP)
        self.assertEqual(create[create.index("--edge-bind-address") + 1], "10.0.0.4")
        self.assertNotIn("root", create[:3])  # the Instance is created as the service user
        self.assertEqual(create[:3], ["runuser", "-u", "contextoctopus"])
        order = self.commands()
        self.assertLess(order.index("useradd --system --home-dir"), order.index("instance create"))
        self.assertLess(order.index("instance create"), order.index("systemctl enable --now"))
        unit = self.system.unit_path.read_text()
        self.assertIn("User=contextoctopus", unit)
        self.assertIn("AmbientCapabilities=CAP_NET_BIND_SERVICE", unit)
        self.assertIn("-m deployment.native run --root", unit)
        self.assertIn("WorkingDirectory=/", unit)
        self.assertNotIn(f"WorkingDirectory={self.system.data_root}", unit)
        command_text = self.system.command_path.read_text()
        self.assertIn("deployment.native.server", command_text)
        self.assertIn("PYTHONSAFEPATH=1", command_text)
        self.assertIn("\ncd /\nexec env ", command_text)
        self.assertIn("update --automatic", self.system.update_unit_path.read_text())
        self.assertIn("NoNewPrivileges=true", self.system.update_unit_path.read_text())
        self.assertIn("TimeoutStartSec=3h", self.system.update_unit_path.read_text())
        self.assertIn("OnUnitActiveSec=6h", self.system.update_timer_path.read_text())
        self.assertIn(str(self.system.update_request), self.system.update_path_unit_path.read_text())
        self.assertIn(f"OC_SERVER_UPDATE_ROOT={self.system.update_state}", unit)
        self.assertEqual(stat.S_IMODE(self.system.update_state.stat().st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(self.system.update_requests.stat().st_mode), 0o700)
        self.assertTrue(any(call[:3] == ["systemctl", "enable", "--now"]
                            and "contextoctopus-update.timer" in call
                            and "contextoctopus-update.path" in call
                            for call in self.system.calls))
        text = "\n".join(self.system.printed)
        self.assertIn("https://home.example/account#claim=2222-3333", text)
        self.assertIn("443", text)
        # The claim is finished without a second command, and the terminal
        # says how to reach the OC from the application.
        self.assertIn("安全码应以 0123456789abcdef 开头", text)
        self.assertIn("认领后这里会自动继续", text)
        self.assertIn("连接我的 OC", text)
        self.assertNotIn("确认后运行", text)
        # Installing again never creates a second Instance or asks for an address.
        self.system.calls.clear()
        self.server.install(self.system, self.runtime, None)
        self.assertNotIn("instance create", self.commands())
        self.assertIn(["systemctl", "restart", "contextoctopus.service"], self.system.calls)

    def test_explicit_host_is_used_without_detection(self) -> None:
        self.server.install(self.system, self.runtime, "oc.example.com")
        create = next(call for call in self.system.calls if "create" in call)
        self.assertEqual(create[create.index("--public-host") + 1], "oc.example.com")

    def test_address_change_keeps_the_concrete_server_interface(self) -> None:
        self.server.install(self.system, self.runtime, "old.example.com")
        self.system.calls.clear()
        self.server.set_address(self.system, "new.example.com")
        change = next(call for call in self.system.calls if "set-address" in call)
        self.assertEqual(change[change.index("--edge-bind-address") + 1], "10.0.0.4")

    def test_update_switches_runtime_and_rolls_back_a_failed_start(self) -> None:
        self.server.install(self.system, self.runtime, PUBLIC_IP)
        newer = _fake_runtime(self.base, "1.1.0-bbbbbbbbbbbb", target_reconcile=True)
        original_stage = self.server._managed_runtime
        stages = []

        def stage_while_live(system, runtime):
            if not stages:
                self.assertNotIn("systemctl stop contextoctopus.service", self.commands())
            stages.append(runtime)
            return original_stage(system, runtime)

        with mock.patch.object(self.server, "_managed_runtime", side_effect=stage_while_live):
            result = self.server.update(self.system, newer)
        self.assertEqual((result["updated"], result["release_id"]), (True, "1.1.0-bbbbbbbbbbbb"))
        managed_newer = self.system.runtimes / "1.1.0-bbbbbbbbbbbb"
        self.assertEqual(Path(os.readlink(self.system.current)), managed_newer)
        self.assertTrue((managed_newer / "runtime.json").is_file())
        self.assertFalse(str(managed_newer).startswith(str(newer.parent)))
        output = "\n".join(self.system.printed)
        self.assertIn("正在准备更新 1.1.0-bbbbbbbbbbbb", output)
        self.assertIn("更新已准备好，正在重启 OC", output)
        self.assertIn("更新完成：1.1.0-bbbbbbbbbbbb", output)
        target_reconcile = next(
            call for call in self.system.calls
            if "reconcile-integration" in call and "1.1.0-bbbbbbbbbbbb" in " ".join(call)
        )
        self.assertEqual(target_reconcile[0], "env")
        self.assertIn("PYTHONSAFEPATH=1", target_reconcile)
        self.assertIn(str(managed_newer / "python/bin/python3"), target_reconcile)
        self.assertEqual(
            target_reconcile[target_reconcile.index("--runtime") + 1], str(managed_newer))
        broken = _fake_runtime(self.base, "1.2.0-cccccccccccc", target_reconcile=True)
        self.system.fail_release = "1.2.0-cccccccccccc"
        backups = self.system.instance / "backups"
        backups.mkdir(parents=True, exist_ok=True)
        (backups / "pre-update-1.2.0-cccccccccccc.zip").write_text("")
        self.system.calls.clear()
        with self.assertRaises(self.server.ServerError) as raised:
            self.server.update(self.system, broken)
        self.assertEqual(raised.exception.code, "update_rolled_back")
        self.assertEqual(Path(os.readlink(self.system.current)), managed_newer)
        self.assertIn("instance restore", self.commands())

    def test_integration_reconcile_accepts_only_the_active_runtime_it_executes_from(self) -> None:
        self.server.install(self.system, self.runtime, PUBLIC_IP)
        active = self.system.current.resolve()
        with mock.patch.object(self.server.sys, "executable", str(active / "python/bin/python3")):
            result = self.server._reconcile_integration(self.system, active)
        self.assertEqual(result, {"reconciled": True, "release_id": "1.0.0-aaaaaaaaaaaa"})
        self.assertIn("PYTHONSAFEPATH=1", self.system.command_path.read_text())
        other = _fake_runtime(self.base, "1.1.0-bbbbbbbbbbbb")
        with mock.patch.object(self.server.sys, "executable", str(other / "python/bin/python3")):
            with self.assertRaises(self.server.ServerError) as raised:
                self.server._reconcile_integration(self.system, other)
        self.assertEqual(raised.exception.code, "runtime_invalid")

    def test_a_legacy_target_uses_the_compatible_templates_without_a_new_command(self) -> None:
        self.server.install(self.system, self.runtime, PUBLIC_IP)
        legacy = _fake_runtime(self.base, "1.1.0-bbbbbbbbbbbb")
        self.system.calls.clear()
        result = self.server.update(self.system, legacy)
        self.assertTrue(result["updated"])
        self.assertFalse(any("reconcile-integration" in call for call in self.system.calls))

    def test_target_integration_failure_rolls_back_before_service_recovery(self) -> None:
        self.server.install(self.system, self.runtime, PUBLIC_IP)
        previous = Path(os.readlink(self.system.current))
        target = _fake_runtime(self.base, "1.1.0-bbbbbbbbbbbb", target_reconcile=True)
        self.system.fail_reconcile_release = "1.1.0-bbbbbbbbbbbb"
        backups = self.system.instance / "backups"
        backups.mkdir(parents=True, exist_ok=True)
        (backups / "pre-update-1.1.0-bbbbbbbbbbbb.zip").write_text("")
        self.system.calls.clear()
        with self.assertRaises(self.server.ServerError) as raised:
            self.server.update(self.system, target)
        self.assertEqual(raised.exception.code, "update_rolled_back")
        self.assertEqual(Path(os.readlink(self.system.current)), previous)
        self.assertIn("instance restore", self.commands())
        self.assertGreaterEqual(
            self.system.calls.count(["systemctl", "start", "contextoctopus.service"]), 1)

    def test_online_update_immediately_reports_check_progress_and_retries(self) -> None:
        manifest_path = self.runtime / "runtime.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["official_home"] = "https://oc.example.com"
        manifest_path.write_text(json.dumps(manifest))
        self.system.current.parent.mkdir(parents=True, exist_ok=True)
        self.system.current.symlink_to(self.runtime, target_is_directory=True)

        def fetch(origin, runtimes, *, current_release_id, progress, status):
            self.assertEqual(origin, "https://oc.example.com")
            progress(1, 100)
            status("retry", 1, 100, 1)
            return {"current": True, "release_id": current_release_id,
                    "runtime": str(self.runtime)}

        with mock.patch("deployment.native.release.fetch_runtime", side_effect=fetch):
            self.assertIsNone(self.server.download_update(self.system))
        output = "\n".join(self.system.printed)
        self.assertIn("正在检查官方更新", output)
        self.assertIn("正在下载更新：1%", output)
        self.assertIn("正在重试（1/5）", output)

    def test_automatic_update_publishes_a_receipt_and_consumes_the_request(self) -> None:
        manifest_path = self.runtime / "runtime.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["official_home"] = "https://oc.example.com"
        manifest_path.write_text(json.dumps(manifest))
        self.system.current.parent.mkdir(parents=True, exist_ok=True)
        self.system.current.symlink_to(self.runtime, target_is_directory=True)
        self.system.update_requests.mkdir(parents=True)
        self.system.update_request.write_text("check-official-release\n")

        with mock.patch("deployment.native.release.fetch_runtime", return_value={
                "current": True, "release_id": "1.0.0-aaaaaaaaaaaa",
                "runtime": str(self.runtime)}):
            result = self.server.automatic_update(self.system)
        self.assertFalse(result["updated"])
        self.assertFalse(self.system.update_request.exists())
        receipt = json.loads(self.system.update_status.read_text())
        self.assertEqual((receipt["schema"], receipt["phase"], receipt["updated"]),
                         ("contextoctopus.server-update/1", "ready", False))

    def test_uninstall_removes_the_main_service_and_update_authority(self) -> None:
        self.server.install(self.system, self.runtime, PUBLIC_IP)
        result = self.server.uninstall(self.system, delete_data=False)
        self.assertTrue(result["removed"])
        for path in (self.system.unit_path, self.system.command_path,
                     self.system.update_unit_path, self.system.update_timer_path,
                     self.system.update_path_unit_path):
            self.assertFalse(path.exists())
        disabled = next(call for call in self.system.calls
                        if call[:3] == ["systemctl", "disable", "--now"])
        self.assertIn("contextoctopus-update.timer", disabled)
        self.assertIn("contextoctopus-update.path", disabled)

    def test_external_runtime_is_staged_with_service_readable_modes(self) -> None:
        private_parent = self.base / "private"
        runtime = _fake_runtime(private_parent, "1.3.0-dddddddddddd")
        os.chmod(runtime, 0o700)
        os.chmod(runtime / "python", 0o700)
        os.chmod(runtime / "python" / "bin" / "python3", 0o700)
        self.server.update(self.system, runtime)
        managed = self.system.runtimes / "1.3.0-dddddddddddd"
        self.assertEqual(Path(os.readlink(self.system.current)), managed)
        self.assertEqual(stat.S_IMODE(managed.stat().st_mode), 0o755)
        self.assertEqual(stat.S_IMODE((managed / "python").stat().st_mode), 0o755)
        self.assertEqual(stat.S_IMODE((managed / "runtime.json").stat().st_mode), 0o644)
        self.assertEqual(stat.S_IMODE((managed / "python/bin/python3").stat().st_mode), 0o755)

    def test_incomplete_runtime_is_refused_before_any_change(self) -> None:
        (self.runtime / "edge" / "caddy").unlink()
        with self.assertRaises(self.server.ServerError) as raised:
            self.server.install(self.system, self.runtime, PUBLIC_IP)
        self.assertEqual(raised.exception.code, "runtime_invalid")
        self.assertEqual(self.system.calls, [])

    def test_install_refuses_a_link_in_place_of_the_root_owned_update_boundary(self) -> None:
        self.system.data_root.mkdir()
        outside = self.base / "outside"
        outside.mkdir()
        self.system.update_state.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(self.server.ServerError) as raised:
            self.server.install(self.system, self.runtime, PUBLIC_IP)
        self.assertEqual(raised.exception.code, "update_state_invalid")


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

    def test_removed_core_is_migrated_after_one_owned_backup(self) -> None:
        from deployment.native import control
        self.initialize()
        bundle = _bundle(self.base)
        calls = []

        def command(root, active, arguments, **kwargs):
            calls.append(arguments)
            if arguments[-1] == "compatibility":
                return {"ok": True, "compatible": False, "migratable": True,
                        "error": "binding_not_found"}
            return {"ok": True, "upgraded": True}

        with mock.patch.object(control, "_core_command", side_effect=command):
            control._activate_runtime_graph(self.root, bundle)
            # A safe retry reuses the release's complete backup; it never
            # overwrites the rollback point with partially migrated data.
            control._activate_runtime_graph(self.root, bundle)
        self.assertEqual([call[-1] for call in calls],
                         ["compatibility", bundle.release_id,
                          "compatibility", bundle.release_id])
        self.assertEqual(len(list((self.root / "backups").glob("pre-update-*.zip"))), 1)

    def test_unknown_graph_damage_is_not_relabelled_as_a_core_migration(self) -> None:
        from deployment.native import control
        self.initialize()
        with mock.patch.object(control, "_core_command", return_value={
                "ok": True, "compatible": False, "migratable": False,
                "error": "schema_invalid",
        }), mock.patch("deployment.native.lifecycle.backup") as backup:
            with self.assertRaises(control.NativeError) as raised:
                control._activate_runtime_graph(self.root, _bundle(self.base))
        self.assertEqual(raised.exception.code, "runtime_graph_incompatible")
        backup.assert_not_called()


if __name__ == "__main__":
    unittest.main()
