from __future__ import annotations

import contextlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from deployment.start_stop import ServiceControlError, _owned_project, control_instance
from desktop.runtime_tests.test_runtime import ROOT


class ServiceControlTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix=".oc-control-tests-", dir=ROOT)
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name) / "instance"
        self.release_root = self.root / "releases" / "test-release"
        self.release_root.mkdir(parents=True)
        self.compose = self.release_root / "compose.yaml"
        self.compose.write_text("test fixture")
        self.docker = Path(self.directory.name) / "docker"
        self.docker.write_text("test executable, never invoked")
        self.receipt = self.root / "state" / "receipts" / "install-test-release.json"
        self.receipt.parent.mkdir(parents=True)
        self.receipt.write_text(json.dumps({"schema": "contextoctopus.install-receipt/1",
                                           "instance_id": "a" * 32, "release_id": "test-release", "ok": True}))
        os.chmod(self.receipt, 0o600)
        self.running = False
        self.commands = []
        self.project_path = str(self.compose)
        self.project_present = True
        self.command_failed = False

    def runner(self, command, cwd):
        self.commands.append(tuple(command))
        if command[1:3] == ("compose", "ls"):
            rows = ([{"Name": "contextoctopus", "ConfigFiles": self.project_path}]
                    if self.project_present else [])
            return subprocess.CompletedProcess(command, 0, json.dumps(rows), "")
        if "start" in command:
            self.running = True
        elif "stop" in command:
            self.running = False
        return subprocess.CompletedProcess(command, 1 if self.command_failed else 0, "", "PRIVATE")

    def control(self, start):
        release = SimpleNamespace(root=self.release_root, compose_path=self.compose)
        modules = {
            "deployment.instance": SimpleNamespace(
                maintenance_lock=lambda root: contextlib.nullcontext(),
                inspect_instance=lambda root: {"instance_id": "a" * 32, "current_release_id": "test-release"},
            ),
            "deployment.release": SimpleNamespace(load_release=lambda root: release, Release=object),
            "deployment.status": SimpleNamespace(
                instance_status=lambda *args, **kwargs: {
                    "installed": True, "ready": self.running, "live": self.running,
                    "containers": [{"state": "running" if self.running else "exited"}],
                },
                _run=self.runner, _probe=lambda item: True,
            ),
        }
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.dict("sys.modules", modules))
            stack.enter_context(mock.patch("os.geteuid", create=True, return_value=self.root.stat().st_uid))
            if os.name == "nt":
                stack.enter_context(mock.patch("deployment.start_stop.stat.S_IMODE", return_value=0o600))
            return control_instance(self.root, start=start, docker=self.docker,
                                    runner=self.runner, probe=lambda p: True, apply=True)

    def test_exact_project_only_and_data_preserving_verbs(self):
        self.assertTrue(self.control(True)["ready"])
        self.assertFalse(self.control(False)["live"])
        self.assertFalse(self.control(False)["live"])
        for command in self.commands:
            self.assertNotIn("down", command)
            self.assertNotIn("--volumes", command)
            self.assertNotIn("prune", command)
            if "start" in command or "stop" in command:
                self.assertIn(str(self.compose), command)
                self.assertIn(str(self.root / "config" / "runtime.env"), command)
                self.assertIn("--project-name", command)
                self.assertIn("contextoctopus", command)
        self.assertTrue(self.compose.exists())

    def test_foreign_project_refused_before_any_mutation(self):
        self.project_path = str(self.compose.parent.parent / "foreign.yaml")
        with self.assertRaisesRegex(ServiceControlError, "not-owned"):
            self.control(False)
        self.assertEqual(len(self.commands), 1)

    def test_absent_project_stop_idempotent_start_never_installs(self):
        self.project_present = False
        self.assertFalse(self.control(False)["live"])
        with self.assertRaisesRegex(ServiceControlError, "recovery"):
            self.control(True)
        self.assertTrue(all("start" not in command and "up" not in command for command in self.commands))

    def test_failed_commands_not_reported_success(self):
        self.command_failed = True
        with self.assertRaisesRegex(ServiceControlError, "start-failed"):
            self.control(True)

    def test_project_shape_and_multiple_configs_rejected(self):
        for value in (None, {}, [None], [{"Name": "contextoctopus"}],
                      [{"Name": "contextoctopus", "ConfigFiles": str(self.compose) + ",extra"}],
                      [{"Name": "contextoctopus", "ConfigFiles": str(self.compose)}] * 2):
            with self.subTest(value=value), self.assertRaises(ServiceControlError):
                _owned_project(value, self.compose)

    def test_updated_release_uses_transition_receipt(self):
        self.receipt.unlink()
        update = self.receipt.parent / "update-operation.json"
        update.write_text(json.dumps({
            "schema": "contextoctopus.update-receipt/1", "ok": True,
            "instance_id": "a" * 32, "release_pointer": {"current": "test-release"},
        }))
        os.chmod(update, 0o600)
        self.assertTrue(self.control(True)["ready"])


if __name__ == "__main__":
    unittest.main()
