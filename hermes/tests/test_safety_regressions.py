"""Offline regressions for private launch, migration and restart ownership."""
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from hermes.mock import migrate
from hermes.mock.operate import controlled_environment, local_docker
from hermes.mock_bootstrap import prepare

ROOT = Path(__file__).resolve().parents[2]


class SafetyTests(unittest.TestCase):
    def test_operate_up_uses_validated_file_not_ambient(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            state = root / "state"
            state.mkdir()
            values = {"HERMES_MOCK_STATE_ROOT": str(state), "HERMES_MODEL": "fixture",
                "HERMES_MODEL_API_KEY": "private-key", "HERMES_MOCK_PASSWORD": "p" * 24,
                "HERMES_WEBUI_PASSWORD": "w" * 24, "HERMES_MOCK_UI_DIST": str(root / "ui"),
                "HERMES_MOCK_ORIGIN": "http://localhost:8788", "HERMES_OC_BASE_URL": "https://oc.invalid",
                "HERMES_OC_MCP_URL": "https://oc.invalid/mcp", "HERMES_MODEL_BASE_URL": "https://model.invalid/v1",
                "CAPTURE_FILE": str(root / "captured.json"), "UID": "1234", "GID": "2345",
                "LARK_APP_ID": "fixture-app", "LARK_APP_SECRET": "fixture-secret",
                "LARK_NOTIFY_CHAT_ID": "fixture-chat"}
            (root / "ui").mkdir()
            (root / "ui/index.html").write_text("fixture")
            (state / "conversation-reporting").mkdir()
            (state / "langbot").mkdir()
            (state / "rsshub-poller").mkdir()
            for role in migrate.ROLES:
                home = state / role if role == "conversation" else state / role / "home"
                home.mkdir(parents=True)
                (home / "config.yaml").write_text("model: {}\n")
                if role != "conversation":
                    for name in ("receipts", "workspaces"):
                        (state / role / name).mkdir()
                prefix = "HERMES_" + role.upper()
                values.update({prefix + "_PROVIDER_ID": role, prefix + "_OC_TOKEN": role + "-token",
                               prefix + "_API_KEY": role + "-key"})
            private = root / "private.env"
            private.write_text("\n".join(k + "=" + v for k, v in values.items()))
            private.chmod(0o600)
            fake = root / "docker"
            fake.write_text("#!" + sys.executable + "\nimport os,json,sys\nfrom pathlib import Path\n"
                "Path(os.environ['CAPTURE_FILE']).write_text(json.dumps({'env':dict(os.environ),'args':sys.argv}))\n")
            fake.chmod(0o700)
            ambient = {"PATH": str(root), "PYTHONDONTWRITEBYTECODE": "1", "COMPOSE_PROJECT_NAME": "core",
                "HERMES_MOCK_STATE_ROOT": "/production", "UID": "0", "GID": "0",
                "HERMES_CRON_OC_TOKEN": "ambient-secret", "HERMES_CRON_PROVIDER_ID": "wrong"}
            command = [sys.executable, "-B", str(ROOT / "hermes/mock/operate.py"), "up",
                       "--env-file", str(private), "--confirm-runtime"]
            subprocess.run(command, env=ambient, check=True, capture_output=True)
            captured = json.loads((root / "captured.json").read_text())
            self.assertEqual(captured["env"]["HERMES_CRON_OC_TOKEN"], "cron-token")
            self.assertEqual(captured["env"]["HERMES_MOCK_STATE_ROOT"], str(state))
            self.assertEqual(captured["env"]["UID"], "1234")
            self.assertNotIn("COMPOSE_PROJECT_NAME", captured["env"])
            self.assertNotIn("ambient-secret", str(captured))
            self.assertIn("unix:///var/run/docker.sock", captured["args"])
            # Wrong directory shape fails before invoking even the fake Docker.
            (root / "captured.json").unlink()
            (state / "cron/home/config.yaml").unlink()
            failed = subprocess.run(command, env=ambient, capture_output=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertFalse((root / "captured.json").exists())

    def test_real_fake_docker_captures_only_private_environment(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            fake = path / "docker"
            fake.write_text("#!" + sys.executable + "\nimport os,json\nprint(json.dumps(dict(os.environ)))\n")
            fake.chmod(0o700)
            ambient = {"PATH": str(path), "UID": "0", "GID": "0", "COMPOSE_PROJECT_NAME": "core",
                       "HERMES_MOCK_STATE_ROOT": "/production", "OC_TOKEN": "ambient-secret"}
            values = {"HERMES_MOCK_STATE_ROOT": "/private", "OC_TOKEN": "private-secret", "UID": "1234"}
            env = controlled_environment(values, "hermes-mock-test", ambient)
            result = subprocess.run(local_docker(["docker", "compose", "version"], path),
                                    env=env, check=True, capture_output=True, text=True)
            captured = json.loads(result.stdout)
            self.assertEqual(captured["HERMES_MOCK_STATE_ROOT"], "/private")
            self.assertEqual(captured["UID"], "1234")
            self.assertEqual(captured["GID"], "1000")
            self.assertNotIn("COMPOSE_PROJECT_NAME", captured)
            self.assertNotIn("ambient-secret", result.stdout)
            for key in ("DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG", "DOCKER_TLS_VERIFY"):
                with self.assertRaises(ValueError):
                    controlled_environment(values, "hermes-mock", {key: "remote"})

    def test_conflicting_preserved_home_fails_before_any_rewrite(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            for key in ("OC_TOKEN", "HERMES_MODEL_API_KEY", "OC_CRON_HERMES_KEY"):
                (home / ".env").write_text(key + "=old-private-value\n")
                (home / "config.yaml").write_text("model: {}\n")
                before = migrate.inventory(home)
                with patch.dict(os.environ, {key: "new-private-value"}):
                    with self.assertRaises(RuntimeError) as error:
                        prepare("cron", home)
                self.assertNotIn("private-value", str(error.exception))
                self.assertEqual(before, migrate.inventory(home))
            with patch.dict(os.environ, {"HERMES_MOCK_ISOLATED_ENV": "1"}):
                with self.assertRaises(RuntimeError):
                    prepare("cron", home / "absent")
            self.assertFalse((home / "absent").exists())

    def test_role_aware_copy_preserves_home_or_complete_state(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for role in migrate.ROLES:
                for kind in (("home",) if role == "conversation" else ("home", "state")):
                    parent = root / (role + kind)
                    parent.mkdir()
                    source = parent / "old"
                    home = source if kind == "home" else source / "home"
                    home.mkdir(parents=True)
                    (home / "config.yaml").write_text("model: {}\n")
                    (home / ".env").write_text("CREDENTIAL=preserved\n")
                    if kind == "state":
                        for name in ("receipts", "workspaces"):
                            (source / name).mkdir()
                            (source / name / "original").write_text(name)
                    before = migrate.inventory(source)
                    target = parent / role
                    manifest = migrate.plan(source, target, role=role, source_type=kind)
                    migrate.copy(manifest, hashlib.sha256(migrate.canonical(manifest)).hexdigest(), writers_stopped=True)
                    new_home = target if role == "conversation" else target / "home"
                    self.assertTrue((new_home / "config.yaml").is_file())
                    self.assertEqual(before, migrate.inventory(source))
                    if kind == "state":
                        self.assertEqual(before, migrate.inventory(target))
                    if role != "conversation":
                        with self.assertRaises(ValueError):
                            migrate.layout(target, role, "home")

    def test_direct_dependency_copy_is_independent_and_preserves_source(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "legacy-langbot"
            source.mkdir()
            (source / "config.json").write_text('{"transport":"lark"}\n')
            target = root / "langbot"
            manifest = migrate.plan(source, target, direct_component="langbot")
            result = migrate.copy(
                manifest,
                hashlib.sha256(migrate.canonical(manifest)).hexdigest(),
                writers_stopped=True,
            )
            self.assertTrue(result["source_preserved"])
            self.assertEqual(migrate.inventory(source), migrate.inventory(target))
            with self.assertRaises(ValueError):
                migrate.plan(source, root / "wrong", direct_component="langbot")

    def test_copy_preserves_safe_symlinks_and_hardlink_topology(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "old"
            source.mkdir()
            original = source / "credential.json"
            original.write_text("private fixture\n")
            os.link(original, source / "credential-hardlink.json")
            (source / "credential-link.json").symlink_to("credential.json")
            target = root / "new"
            manifest = migrate.plan(source, target)
            migrate.copy(manifest, hashlib.sha256(migrate.canonical(manifest)).hexdigest(),
                         writers_stopped=True)
            self.assertTrue((target / "credential-link.json").is_symlink())
            self.assertEqual(os.stat(target / "credential.json").st_ino,
                             os.stat(target / "credential-hardlink.json").st_ino)

    def test_copy_accepts_virtualenv_link_chain_but_rejects_lexical_escape(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "old"
            bin_dir = source / ".venv/bin"
            bin_dir.mkdir(parents=True)
            (bin_dir / "python").symlink_to("/usr/bin/python3")
            (bin_dir / "python3").symlink_to("python")
            target = root / "new"
            manifest = migrate.plan(source, target)
            migrate.copy(manifest, hashlib.sha256(migrate.canonical(manifest)).hexdigest(),
                         writers_stopped=True)
            self.assertEqual(os.readlink(target / ".venv/bin/python"), "/usr/bin/python3")
            self.assertEqual(os.readlink(target / ".venv/bin/python3"), "python")
            self.assertEqual(migrate.inventory(source), migrate.inventory(target))

            escaped = root / "escaped"
            escaped.mkdir()
            (escaped / "link").symlink_to("../outside")
            with self.assertRaisesRegex(ValueError, "symlink escapes"):
                migrate.plan(escaped, root / "refused")

    def test_cron_main_never_reconciles_owner_jobs(self):
        import asyncio
        import signal
        from types import SimpleNamespace
        tree = ast.parse((ROOT / "hermes/instances/cron/service.py").read_text())
        main = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "main")
        self.assertNotIn("reconcile", ast.unparse(main))
        class Adapter:
            def __init__(self, *args):
                pass
            async def connect(self):
                return True
            async def disconnect(self):
                pass
        class Stop:
            def set(self):
                pass
            async def wait(self):
                return None
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            jobs = home / "jobs.json"
            jobs.write_text(json.dumps({"jobs": [{"name": "idea-top3", "enabled": False,
                "prompt": "owner edit"}, {"name": "retired", "enabled": True}]}))
            before = migrate.inventory(home)
            namespace = {"os": os, "Path": lambda p: home, "signal": signal,
                "ensure_instance_home": lambda p: None, "load_instance_environment": lambda p: (),
                "validate_instance_profile": lambda p: None, "PlatformConfig": lambda **kw: kw,
                "CronAgentApi": Adapter, "asyncio": SimpleNamespace(Event=Stop,
                    get_running_loop=lambda: SimpleNamespace(add_signal_handler=lambda *a: None))}
            exec(compile(ast.Module(body=[main], type_ignores=[]), "cron-main", "exec"), namespace)
            with patch.dict(os.environ, {"HERMES_HOME": "/state/home", "OC_CRON_HERMES_KEY": "fixture"}):
                asyncio.run(namespace["main"]())
            self.assertEqual(before, migrate.inventory(home))

    def test_restart_after_ack_running_reports_unknown_once(self):
        import threading
        import types
        from hermes.reporting import Reporter
        from hermes.tests.test_report_delivery import RealClient, REFS
        source = ast.parse((ROOT / "hermes/resource_agents/service.py").read_text())
        cls = next(n for n in source.body if isinstance(n, ast.ClassDef) and n.name == "ResourceAgentApi")
        methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in {"__init__", "_report_recovery"}]
        class Base:
            def __init__(self, config):
                self._run_statuses = {}
        class Budget:
            def __init__(self, *args, **kwargs):
                pass
        tree = ast.Module(body=[ast.ClassDef(name="Recovered", bases=[ast.Name(id="Base", ctx=ast.Load())],
            keywords=[], body=methods, decorator_list=[])], type_ignores=[])
        namespace = {"Base": Base, "Reporter": Reporter, "Path": Path, "os": os,
                     "json": json, "threading": threading, "ExecutionBudget": Budget}
        exec(compile(ast.fix_missing_locations(tree), "resource-recovery", "exec"), namespace)
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"HERMES_INSTANCE": "team"}):
            root = Path(folder)
            state = root / "receipts"
            reporter = Reporter(state, "team")
            reporter.record("run", "run_orphan", {"definition_id": "old-session", "status": "running"})
            client = RealClient(root / "oc.db")
            while reporter.outbox.deliver_one(client, REFS, "hermes-test"):
                pass
            (state / "run_orphan.json").write_text(json.dumps({"run_id": "run_orphan",
                "session_id": "old-session", "status": "running", "output": "PRIVATE OUTPUT"}))
            recovered = namespace["Recovered"](None, state, workspaces=root / "workspaces")
            namespace["Recovered"](None, state, workspaces=root / "workspaces")
            while recovered.reporter.outbox.deliver_one(client, REFS, "hermes-test"):
                pass
            reports = [args for kind, args in client.calls if kind == "run"]
            self.assertEqual([r["state"] for r in reports], ["running", "unknown"])
            self.assertEqual([r["sequence"] for r in reports], [1, 2])
            self.assertNotIn("PRIVATE OUTPUT", str(client.calls))
            self.assertEqual(json.loads((state / "run_orphan.json").read_text())["status"], "interrupted")


if __name__ == "__main__":
    unittest.main()
