"""Focused enrollment tests; all scratch state stays under distribution/.gen."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from distribution.client.enrollment import CliEffects, EnrollmentError, NEXT_STEP, enroll
from distribution.client.state.layout import ClientLayout, atomic_private_write

ROOT = Path(__file__).resolve().parents[2]
SCRATCH = ROOT / "distribution/.gen"


def write(path, value):
    atomic_private_write(path, (json.dumps(value) + "\n").encode() if not isinstance(value, str)
                         else (value + "\n").encode())


class Effects:
    """Enrollment has two effects: the Client bootstrap and the MCP check."""

    def __init__(self):
        self.calls = []
        self.fail = None
        self.mcp_state = "connected"

    def bootstrap(self, agent, code):
        self.calls.append(("bootstrap", agent, code))
        if self.fail == "bootstrap":
            raise EnrollmentError("client-command-failed")

    def mcp(self, agent):
        self.calls.append(("mcp", agent))
        if self.fail == "mcp":
            raise EnrollmentError("mcp-initialize-or-tools-failed")
        return {"state": self.mcp_state, "initialize": True, "tools_list": True}


class EnrollmentTests(unittest.TestCase):
    def setUp(self):
        SCRATCH.mkdir(exist_ok=True, parents=True)
        self.temp = tempfile.TemporaryDirectory(prefix="enrollment-", dir=SCRATCH)
        self.addCleanup(self.temp.cleanup)
        self.layout = ClientLayout(Path(self.temp.name) / "client")
        # Windows-mounted source trees do not expose chmod metadata in WSL.
        # Model only this fixture's POSIX mode bits; production guards remain
        # unchanged and deployment acceptance still needs the real user Home.
        probe = Path(self.temp.name) / "permission-probe"
        probe.write_text("")
        probe.chmod(0o600)
        if probe.stat().st_mode & 0o077:
            original_stat = Path.stat
            prefix = str(Path(self.temp.name))
            def fixture_stat(path, *args, **kwargs):
                value = original_stat(path, *args, **kwargs)
                if str(path).startswith(prefix):
                    fields = list(value)
                    fields[0] &= ~0o077
                    return os.stat_result(fields)
                return value
            mode_double = patch.object(Path, "stat", fixture_stat)
            mode_double.start()
            self.addCleanup(mode_double.stop)
        self.fx = Effects()
        self.events = []

    def run_enroll(self, name="claude", **kwargs):
        return enroll(name, layout=self.layout, effects=self.fx, emit=self.events.append, **kwargs)

    def receipt(self, name="claude"):
        return json.loads((self.layout.root / "receipts/enrollment" / (name + ".json")).read_text())

    def test_ready_after_bootstrap_and_mcp_names_the_dispatch_next_step(self):
        result = self.run_enroll()
        self.assertEqual(result["status"], "ready")
        self.assertEqual([call[0] for call in self.fx.calls], ["bootstrap", "mcp"])
        self.assertEqual(result["next"], NEXT_STEP)
        self.assertEqual(result["next"]["role"], "work/claim")
        self.assertEqual(self.receipt(), result)
        self.assertEqual([event.get("stage") for event in self.events if event.get("event") == "stage"],
                         ["bootstrap", "mcp"])

    def test_no_managed_runtime_effects_exist(self):
        result = self.run_enroll("codex")
        serialized = json.dumps(result)
        for retired in ("managed", "provider", "host", "runtime"):
            self.assertNotIn(retired, serialized.lower())

    def test_aliases_resolve_and_generic_mcp_is_accepted(self):
        self.assertEqual(self.run_enroll("cc")["agent"], "claude")
        self.assertEqual(self.run_enroll("mcp")["agent"], "mcp")
        with self.assertRaises(ValueError):
            self.run_enroll("unknown-agent")

    def test_transport_only_registration_is_partial(self):
        self.fx.mcp_state = "transport-verified"
        result = self.run_enroll("pi")
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["mcp"]["reason"], "external-mcp-registration-required")

    def test_failures_are_retryable_with_the_same_command(self):
        for stage in ("bootstrap", "mcp"):
            self.fx.fail = stage
            result = self.run_enroll()
            self.assertEqual(result["status"], "error")
            self.assertEqual(result["stage"], stage)
            self.assertTrue(result["retryable"])
            self.assertEqual(result["retry_command"], "oc enroll --agent claude")
        self.fx.fail = None
        self.assertEqual(self.run_enroll()["status"], "ready")

    def test_browser_approval_is_retryable_same_command_without_secret_in_receipt(self):
        secret = "private-pkce-verifier"
        write(self.layout.root / "pending-link.json", {
            "verification_uri": "https://oc.test/link?user_code=PUBLIC",
            "expires_at": 123, "code_verifier": secret,
        })
        with patch.object(self.fx, "bootstrap", side_effect=EnrollmentError("browser-approval-required")):
            result = self.run_enroll()
        self.assertEqual(result["status"], "waiting-approval")
        self.assertEqual(result["continue_command"], "oc enroll --agent claude --code <browser-code>")
        self.assertNotIn(secret, json.dumps(result))
        self.assertNotIn(secret, json.dumps(self.receipt()))
        self.assertEqual(self.run_enroll(code="BROWSER-CODE")["status"], "ready")
        self.assertIn(("bootstrap", "claude", "BROWSER-CODE"), self.fx.calls)

    def test_real_mcp_registration_and_bridge_reuses_ledgers_preserving_existing_hands(self):
        write(self.layout.root / "app-base-url", "https://oc.test")
        write(self.layout.root / "credentials/client-device", "client-workload")
        write(self.layout.root / "credentials/hands/claude-code", "claude-workload")
        original = {"client-device": {"kind": "client", "label": "client-local"},
                    "claude-code": {"kind": "hand", "label": "claude-local"}}
        write(self.layout.root / "credentials/index.json",
              {"schema": "oc.client-credentials/1", "credentials": original})
        write(self.layout.root / "targets.json", ["claude-code"])
        effects = CliEffects(ROOT / "distribution/cli/oc", self.layout)
        replies = '{"id":1,"result":{"protocolVersion":"2025-03-26"}}\n{"id":2,"result":{"tools":[]}}\n'
        with patch("distribution.client.mcp_registration._issue", return_value={
            "token": "generic-mcp-workload", "label": "mcp-local",
        }) as issue, patch.object(effects, "_run", return_value=replies):
            self.assertEqual(effects.mcp("claude")["state"], "connected")
            self.assertEqual(effects.mcp("claude")["state"], "connected")
            self.assertEqual(issue.call_count, 1)
        current = json.loads((self.layout.root / "credentials/index.json").read_text())["credentials"]
        self.assertEqual({key: current[key] for key in original}, original)
        self.assertEqual(set(current), {"client-device", "claude-code", "mcp"})
        self.assertEqual((self.layout.root / "credentials/hands/claude-code").read_text().strip(), "claude-workload")
        self.assertEqual(set(json.loads((self.layout.root / "targets.json").read_text())), {"claude-code", "mcp"})


class BootstrapIntegrationTests(unittest.TestCase):
    def test_pristine_cli_recovers_connected_endpoint_from_client_state(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="cli-endpoint-state-", dir=SCRATCH) as directory:
            root = Path(directory)
            home = root / "home"
            saved = home / ".oc/client/app-base-url"
            saved.parent.mkdir(parents=True)
            saved.write_text("https://carter-oc.example/\n")
            saved.chmod(0o600)
            source = (ROOT / "distribution/cli/oc").read_text()
            source = source[:source.rfind('\ncase "${1:-}"')]
            script = root / "oc"
            script.write_text(source + "\n_oc_app_base\n")
            environment = {**os.environ, "HOME": str(home)}
            environment.pop("OC_APP_BASE_URL", None)
            result = subprocess.run(
                ["bash", str(script)], env=environment, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "https://carter-oc.example")

    def test_copilot_reuses_existing_generic_device_grant_without_new_permission_kind(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="copilot-device-grant-", dir=SCRATCH) as directory:
            root = Path(directory)
            home = root / "home"
            (home / ".oc/client").mkdir(parents=True)
            source = (ROOT / "distribution/cli/oc").read_text()
            source = source[:source.rfind('\ncase "${1:-}"')]
            script = root / "oc"
            script.write_text(source + r'''
curl() {
  local output="" data=""
  while [ $# -gt 0 ]; do
    case "$1" in
      -o) output="$2"; shift 2 ;;
      -d) data="$2"; shift 2 ;;
      *) shift ;;
    esac
  done
  cp "${data#@}" "$HOME/request.json"
  printf '{"user_code":"PUBLIC","verification_uri_complete":"https://oc.test/link?user_code=PUBLIC","expires_in":600}\n' > "$output"
}
_device_enroll https://oc.test copilot machine://one local "" "$HOME/exchange.json"
''')
            result = subprocess.run(["bash", str(script)], env={
                **os.environ, "HOME": str(home), "TMPDIR": str(root)},
                stdin=subprocess.DEVNULL, capture_output=True, text=True)
            self.assertEqual(result.returncode, 75, result.stderr)
            self.assertEqual(json.loads((home / "request.json").read_text())["agent"], "mcp")
            self.assertEqual(json.loads((home / ".oc/client/pending-link.json").read_text())["agent"], "copilot")

    def test_client_pack_contains_enrollment_with_owned_ledger_not_desktop_glue(self):
        from distribution.package.build_client import build, sources
        payload = sources()
        self.assertIn("distribution/client/enrollment.py", payload)
        self.assertIn("hands/adapters/catalog.py", payload)
        self.assertNotIn("distribution/client/product_rpc.py", payload)
        self.assertFalse(any(path.startswith("desktop/") for path in payload))
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="enroll-client-pack-", dir=SCRATCH) as directory:
            root = Path(directory)
            build(root / "bundle")
            unpack = root / "unpack"
            unpack.mkdir()
            with tarfile.open(root / "bundle/client.tar.gz") as archive:
                archive.extractall(unpack, filter="data")
            installed = root / "installed"
            installed.mkdir()
            original = installed / "user-original.txt"
            original.write_text("not OC-owned")
            command = [sys.executable, str(unpack / "apply.py"), "--root", str(installed),
                       "--state", str(root / "state/user.json"), "--config", str(root / "config")]
            environment = {**os.environ, "TMPDIR": str(root)}
            for expected in ("applied", "noop"):
                result = subprocess.run(command, env=environment, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), expected)
            ledger = json.loads((root / "state/user.json").read_text())
            owned = {row["path"] for row in ledger["owned_files"]}
            self.assertIn("distribution/client/enrollment.py", owned)
            self.assertNotIn("distribution/client/product_rpc.py", owned)
            self.assertEqual(original.read_text(), "not OC-owned")

    def test_retired_managed_flags_fail_without_install_side_effect(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="cli-enroll-", dir=SCRATCH) as directory:
            root = Path(directory)
            home = root / "home"
            home.mkdir()
            script = root / "oc"
            script.write_text((ROOT / "distribution/cli/oc").read_text())
            for arguments in (["--agent", "claude", "--managed"],
                              ["--agent", "codex", "--managed", "--confirmed"]):
                result = subprocess.run(["bash", str(script), "enroll", *arguments],
                                        env={**os.environ, "HOME": str(home)},
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 64)
                self.assertEqual(json.loads(result.stdout)["error"]["code"], "managed-enrollment-retired")
                self.assertEqual(list(home.iterdir()), [])

    def test_real_bootstrap_partial_retry_add_agent_preserves_config_and_credentials(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="bootstrap-enroll-", dir=SCRATCH) as directory:
            root = Path(directory)
            home = root / "home"
            home.mkdir()
            config = home / ".codex/config.toml"
            config.parent.mkdir()
            original = '# user comments\nmodel = "original-model"\n[mcp_servers.foreign]\ncommand = "foreign"\n'
            config.write_text(original)
            declaration = root / "adapter"
            declaration.mkdir()
            (declaration / "mcp-registration.json").write_text(json.dumps({"servers": {
                "oc-app": {"command": "oc", "args": ["mcp", "proxy", "--hand", "codex"]}}}))
            source = (ROOT / "distribution/cli/oc").read_text()
            # Keep every production transaction; replace only network/package
            # effects and use the real conservative Codex config writer.
            source = source[:source.rfind('\ncase "${1:-}"')]
            if '\ncase "$' in source[-1200:]:
                raise AssertionError("unexpected CLI dispatcher")
            script = root / "oc"
            binary = root / "bin"
            binary.mkdir()
            python = binary / "python3"
            python.write_text('#!/bin/sh\nexec "' + sys.executable + '" "$@"\n')
            python.chmod(0o700)
            script.write_text(source + r'''
_oc_app_base() { printf 'https://oc.test\n'; }
_device_enroll() {
  printf '{"principal_ref":"principal://owner","client_credential":"client-1","credential_label":"local-client","machine_ref":"%s"}\n' "$3" > "$6"
}
_client_component_install() {
  mkdir -p "$HOME/.oc/client"
  printf 'https://oc.test\n' > "$HOME/.oc/client/app-base-url"
  chmod 600 "$HOME/.oc/client/app-base-url"
  if [ ! -f "$HOME/attempted" ]; then touch "$HOME/attempted"; return 1; fi
}
curl() {
  local output="" arg
  while [ $# -gt 0 ]; do
    if [ "$1" = -o ]; then output="$2"; shift 2; else shift; fi
  done
  printf '{"token":"hand-1"}\n' > "$output"
  printf 'issued\n' >> "$HOME/issuances"
}
_remote_apply() {
  if [ "$1" = codex ]; then
    _codex_mcp_matches "$OC_TEST_DECLARATION" || _codex_config_add_managed "$OC_TEST_DECLARATION"
  fi
}
_codex_mcp_matches() { _codex_config_registration_status "$1"; }
cmd_bootstrap --agent "$1" --reuse-enrollment
''')
            environment = {**os.environ, "HOME": str(home), "TMPDIR": str(root),
                           "PYTHONPATH": str(ROOT), "OC_TEST_DECLARATION": str(declaration),
                           "PATH": str(binary) + os.pathsep + os.environ.get("PATH", "")}
            for key in ("OC_ACCOUNT_TOKEN", "OC_CLIENT_HOME", "OC_APP_BASE_URL", "CODEX_HOME"):
                environment.pop(key, None)
            first = subprocess.run(["bash", str(script), "codex"], env=environment,
                                   capture_output=True, text=True)
            self.assertNotEqual(first.returncode, 0)
            for agent in ("codex", "codex", "claude", "pi", "copilot"):
                result = subprocess.run(["bash", str(script), agent], env=environment,
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(config.read_text().startswith(original))
            self.assertEqual(config.read_text().count("# BEGIN OC managed MCP"), 1)
            client = home / ".oc/client"
            index = json.loads((client / "credentials/index.json").read_text())
            self.assertEqual(set(index["credentials"]), {"client-device", "codex", "claude-code", "pi", "copilot"})
            self.assertEqual(set(json.loads((client / "targets.json").read_text())), {"codex", "claude-code", "pi", "copilot"})
            self.assertNotEqual(index["credentials"]["pi"]["label"], index["credentials"]["copilot"]["label"])
            self.assertEqual((client / "credentials/client-device").read_text().strip(), "client-1")
            self.assertEqual((home / "issuances").read_text().count("issued"), 4)


if __name__ == "__main__":
    unittest.main()
