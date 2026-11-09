"""The desktop facade drives the local center through deployment.native only."""

import unittest
from pathlib import Path
from unittest import mock

from desktop import runtime
from deployment.native import control


class NativeCenterEffectsTests(unittest.TestCase):
    def setUp(self):
        self.effects = runtime.Effects()
        self.root = Path("/tmp/oc-native-facade-test/instance")

    def test_install_creates_starts_and_advances_owner(self):
        calls = []
        with mock.patch.object(control, "create", side_effect=lambda root, **kw: calls.append(("create", kw)) or {
                "origin": "http://127.0.0.1:8787", "instance_id": "a" * 32}), \
                mock.patch.object(control, "start", side_effect=lambda root, **kw: calls.append(("start",)) or {}), \
                mock.patch.object(control, "owner_continue", return_value={"state": "waiting_for_owner"}):
            result = self.effects.install(self.root, "a" * 32, {}, self.root.parent / "acq")
        self.assertEqual(result, {"origin": "http://127.0.0.1:8787", "instanceId": "a" * 32})
        self.assertEqual(calls[0], ("create", {"instance_id": "a" * 32}))
        self.assertEqual(calls[1], ("start",))

    def test_native_errors_become_facade_errors_with_person_messages(self):
        error = control.NativeError("port_in_use", "端口 8787 已被其他程序占用。")
        with mock.patch.object(control, "start", side_effect=error):
            with self.assertRaises(runtime.FacadeError) as raised:
                self.effects.local_control(self.root, True)
        self.assertEqual(raised.exception.code, "port_in_use")

    def test_prepare_create_blocks_on_doctor_failure_without_side_effects(self):
        report = {"host_ready": False, "failures": ["disk"],
                  "checks": [{"id": "disk", "status": "fail", "summary": "磁盘空间不足"}]}
        with mock.patch.object(control, "doctor", return_value=report), \
                mock.patch.object(control, "create") as create:
            with self.assertRaises(runtime.FacadeError) as raised:
                self.effects.prepare_create(self.root, {})
        self.assertEqual(raised.exception.code, "prerequisite_missing")
        create.assert_not_called()

    def test_status_is_reduced_to_booleans(self):
        with mock.patch.object(control, "status", return_value={
                "installed": True, "live": True, "ready": False, "ownerReady": False,
                "origin": "http://127.0.0.1:8787", "services": {"oc-app": {}}}):
            self.assertEqual(self.effects.local_status(self.root),
                             {"installed": True, "live": True, "ready": False, "ownerReady": False})

    def test_facade_never_references_containers(self):
        source = Path(runtime.__file__).read_text(encoding="utf-8")
        for term in ("docker", "compose", "_wsl_deployment", "installerImage\": values"):
            self.assertNotIn(term, source.lower() if term == "docker" else source)


if __name__ == "__main__":
    unittest.main()
