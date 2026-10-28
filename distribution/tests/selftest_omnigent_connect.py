"""Connection orchestration never replaces an existing CLI or needs a Task."""
from pathlib import Path
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from distribution.client.omnigent_host import HostLifecycle, RECEIPT_SCHEMA, save_server


class ConnectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="oc-connect-test-")
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.host = HostLifecycle(root / "receipt.json", root / "config.json")
        self.status_call = patch.object(self.host, "_call", return_value=subprocess.CompletedProcess([], 0, stdout='{"daemons":[]}'))
        self.call = self.status_call.start()
        self.addCleanup(self.status_call.stop)

    def connect(self, installed, **kwargs):
        with patch.object(self.host, "_require_node"), \
             patch.object(self.host, "_binary", return_value="/bin/omni" if installed else None), \
             patch.object(self.host, "install") as install, \
             patch.object(self.host, "login") as login, \
             patch.object(self.host, "pair") as pair, \
             patch.object(self.host, "status") as status:
            self.host.connect("https://runtime.test/", **kwargs)
            return install, login, pair, status

    def test_existing_cli_not_overwritten_or_claimed(self):
        install, login, pair, status = self.connect(True)
        install.assert_not_called()
        login.assert_called_once_with("https://runtime.test")
        pair.assert_called_once_with("https://runtime.test", non_interactive=False, machine_ref=None)
        status.assert_called_once_with("https://runtime.test")
        self.assertFalse(self.host.state_path.exists())

    def test_missing_cli_installs_pinned_source(self):
        install, _, _, _ = self.connect(False, source="/locked/source")
        install.assert_called_once_with(source="/locked/source", wheel=None)

    def test_noninteractive_does_not_login(self):
        _, login, pair, _ = self.connect(True, non_interactive=True)
        login.assert_not_called()
        pair.assert_called_once_with("https://runtime.test", non_interactive=True, machine_ref=None)

    def test_explicit_machine_link(self):
        _, _, pair, _ = self.connect(True, machine_ref="machine://beijing")
        self.assertEqual(pair.call_args.kwargs["machine_ref"], "machine://beijing")

    def test_bad_inputs_do_not_mutate(self):
        with patch.object(self.host, "install") as install, patch.object(self.host, "login") as login:
            for url, machine in (("https://secret@host", None), ("https://host", "beijing")):
                with self.assertRaises(ValueError):
                    self.host.connect(url, machine_ref=machine)
            install.assert_not_called()
            login.assert_not_called()

    def test_oc_owned_executable_need_not_be_on_path(self):
        executable = Path(self.temp.name) / "omnigent"
        executable.write_text("#!/bin/sh\nexit 0\n")
        executable.chmod(0o700)
        self.host.state_path.write_text(json.dumps({"schema": RECEIPT_SCHEMA,
            "component": "omnigent-host", "binary": str(executable)}))
        with patch("distribution.client.omnigent_host.shutil.which", return_value=None):
            self.assertEqual(self.host._binary(), str(executable))

    def test_login_failure_does_not_start_host(self):
        with patch.object(self.host, "_require_node"), patch.object(self.host, "_binary", return_value="/bin/omni"), \
             patch.object(self.host, "login", side_effect=RuntimeError("login failed")), \
             patch.object(self.host, "pair") as pair:
            with self.assertRaises(RuntimeError):
                self.host.connect("https://runtime.test")
            pair.assert_not_called()

    def test_live_host_is_reused_without_login_or_enable(self):
        self.call.return_value.stdout = json.dumps({"daemons": [{
            "server_url": "https://runtime.test", "process": "online",
            "host_status": "online", "host_id": "host-1",
        }]})
        _, login, pair, _ = self.connect(True)
        login.assert_not_called()
        pair.assert_not_called()

    def test_other_or_unconfirmed_live_host_is_never_restarted(self):
        for url, state in (("https://other.test", "online"), ("https://runtime.test", None)):
            self.call.return_value.stdout = json.dumps({"daemons": [{
                "server_url": url, "process": "online", "host_status": state, "host_id": "host-1",
            }]})
            with self.assertRaises(RuntimeError):
                self.connect(True)

    def test_live_link_failure_can_retry_without_restarting(self):
        self.call.return_value.stdout = json.dumps({"daemons": [{
            "server_url": "https://runtime.test", "process": "online",
            "host_status": "online", "host_id": "host-1",
        }]})
        with patch.object(self.host, "_binary", return_value="/bin/omni"), \
             patch.object(self.host, "pair") as pair, \
             patch.object(self.host, "runtime_linker", side_effect=[RuntimeError("unavailable"), {}]):
            with self.assertRaises(RuntimeError):
                self.host.connect("https://runtime.test", machine_ref="machine://beijing")
            self.host.connect("https://runtime.test", machine_ref="machine://beijing")
            pair.assert_not_called()

    def test_managed_agent_launches_are_generic_and_pin_the_connected_runtime(self):
        save_server(self.host.config_path, "https://runtime.test/")
        for public_name, native_name in (
            ("pi", "pi"), ("codex", "codex"), ("claude", "claude"),
            ("claude-code", "claude"),
        ):
            self.host.launch_agent(public_name, ("--resume",))
            self.call.assert_called_with([
                native_name, "--server", "https://runtime.test", "--resume",
            ])

    def test_managed_agent_rejects_unknown_names_and_runtime_override(self):
        save_server(self.host.config_path, "https://runtime.test")
        for agent, arguments in (("anything;sh", ()), ("pi", ("--server", "https://other.test"))):
            with self.assertRaises(ValueError):
                self.host.launch_agent(agent, arguments)

    def test_managed_agent_requires_oc_connect_first(self):
        with self.assertRaisesRegex(ValueError, "run `oc connect`"):
            self.host.launch_agent("pi")


if __name__ == "__main__":
    unittest.main()
