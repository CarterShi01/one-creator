"""Focused enrollment tests; all scratch state stays under distribution/.gen."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from distribution.client.enrollment import (
    CliEffects, EnrollmentError, METADATA_SCHEMA, authenticated_metadata, enroll,
)
from distribution.client.omnigent_host import HostLifecycle, link_runtime_host
from distribution.client.state.layout import ClientLayout, atomic_private_write
from hands.adapters.catalog import adapters, entry_capabilities

ROOT = Path(__file__).resolve().parents[2]
SCRATCH = ROOT / "distribution/.gen"


def write(path, value):
    atomic_private_write(path, (json.dumps(value) + "\n").encode() if not isinstance(value, str)
                         else (value + "\n").encode())


class Effects:
    def __init__(self, layout):
        self.layout = layout
        self.calls = []
        self.fail = None
        self.identity = {"machine_ref": "machine://admitted-local",
                         "principal_ref": "principal://owner", "admitted": True}
        self.provider = {"name": "omnigent", "state": "available",
                         "server_url": "https://provider.test/runtime"}
        self.facts = {key: True for key in ("dependencies_available",
                      "sandbox_dependencies_available", "managed_terminal_dependencies_available",
                      "host_online", "provider_reported_readiness", "preflight_available")}
        self.host = HostLifecycle(layout.root / "host.json", layout.root / "host-config.json")
        self.host.runtime_linker = self.link
        self.live = False
        self.enabled = 0
        self.logins = 0
        self.links = []

    def effect(self, name, *args):
        self.calls.append((name, *args))
        if self.fail == name:
            raise EnrollmentError("provider-auth-required" if name == "check" else name + "-failed")

    def bootstrap(self, agent, code):
        self.effect("bootstrap", agent, code)
        write(self.layout.root / "machine-ref", "machine://admitted-local")
        write(self.layout.root / "principal-ref", "principal://owner")

    def mcp(self, agent):
        self.effect("mcp", agent)
        return {"state": "connected", "initialize": True, "tools_list": True,
                "native_registration": "installed"}

    def metadata(self):
        self.effect("metadata")
        return {"schema": METADATA_SCHEMA, "identity": self.identity, "provider": self.provider}

    def ensure_runtime(self, server):
        self.effect("runtime-install", server)
        return {"ownership": "owned-installation"}

    def prepare(self, agent):
        self.effect("prepare", agent)

    def link(self, host, machine):
        self.effect("link", host, machine)
        self.links.append((host, machine))

    def connect(self, server, machine):
        self.effect("connect", server, machine)

        def call(arguments, **kwargs):
            self.calls.append(("provider-cli", *arguments))
            if arguments[:2] == ["host", "enable"]:
                self.enabled += 1
                self.live = True
            if arguments[:1] == ["login"]:
                self.logins += 1
            rows = [{"server_url": server, "process": "online", "host_status": "online",
                     "host_id": "host-single"}] if self.live else []
            return subprocess.CompletedProcess(arguments, 0, stdout=json.dumps({"daemons": rows}))

        # Real safe connect/pair/link orchestration, only public effects doubled.
        with patch.object(self.host, "_binary", return_value="/owned/omnigent"), \
             patch.object(self.host, "_require_node"), patch.object(self.host, "_call", side_effect=call):
            self.host.connect(server, machine_ref=machine)

    def check(self, agent):
        self.effect("check", agent)
        return self.facts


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
        self.fx = Effects(self.layout)
        self.events = []

    def run_enroll(self, name="claude", **kwargs):
        return enroll(name, managed=kwargs.pop("managed", True),
                      confirmed=kwargs.pop("confirmed", True), layout=self.layout,
                      effects=self.fx, emit=self.events.append, **kwargs)

    def test_no_hidden_consent_or_effects(self):
        result = self.run_enroll(confirmed=False)
        self.assertEqual(result["error"]["code"], "managed-consent-required")
        self.assertEqual(self.fx.calls, [])
        self.assertFalse(self.layout.root.exists())

    def test_new_managed_enrollment_real_host_and_receipt(self):
        result = self.run_enroll()
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["managed"]["state"], "preflight-ready")
        self.assertEqual(self.fx.enabled, 1)
        self.assertEqual(self.fx.links, [("host-single", "machine://admitted-local")])
        self.assertEqual(json.loads((self.layout.root / "receipts/enrollment/claude.json").read_text()), result)
        self.assertEqual(result["capabilities"]["original_cli"]["state"], "unsupported")
        self.assertFalse(result["capabilities"]["managed_launch"]["reenrollment_required"])

    def test_existing_mcp_only_then_repeated_and_additional_agent_reuses_one_host(self):
        mcp = self.run_enroll(managed=False, confirmed=False)
        self.assertEqual(mcp["managed"]["state"], "not-requested")
        self.assertFalse(any(row[0] == "metadata" for row in self.fx.calls))
        self.fx.live = True
        for name in ("claude", "claude", "codex"):
            result = self.run_enroll(name)
            self.assertEqual(result["status"], "ready")
        self.assertEqual(self.fx.enabled, 0)
        self.assertEqual(self.fx.logins, 0)
        self.assertEqual(len(self.fx.links), 3)

    def test_failed_link_retries_without_restarting_existing_host(self):
        self.fx.live, self.fx.fail = True, "link"
        result = self.run_enroll()
        self.assertEqual((result["status"], result["stage"]), ("partial", "host-connect"))
        self.fx.fail = None
        self.assertEqual(self.run_enroll()["status"], "ready")
        self.assertEqual(self.fx.enabled, 0)

    def test_provider_auth_failure_preserves_mcp_and_reports_exact_stage(self):
        self.fx.fail = "check"
        result = self.run_enroll()
        self.assertEqual((result["status"], result["stage"]), ("partial", "agent-check"))
        self.assertEqual(result["error"]["code"], "provider-auth-required")
        self.assertEqual(result["mcp"]["state"], "connected")
        self.assertNotEqual(result["managed"]["state"], "preflight-ready")
        self.fx.fail = None
        self.assertEqual(self.run_enroll()["status"], "ready")
        self.assertEqual(self.fx.enabled, 1)

    def test_unavailable_provider_or_absent_route_never_infers_oc_address(self):
        for provider in ({"name": "omnigent", "state": "unavailable"},
                         {"name": "omnigent", "state": "available"}):
            self.fx.provider = provider
            result = self.run_enroll()
            self.assertEqual(result["error"]["code"], "provider-address-unavailable")
        self.assertFalse(any(row[0] == "connect" for row in self.fx.calls))

    def test_scoped_machine_and_owner_must_match_before_any_host_effect(self):
        for key, value in (("machine_ref", "machine://another"), ("principal_ref", "principal://other"),
                           ("admitted", False)):
            old = self.fx.identity[key]
            self.fx.identity[key] = value
            result = self.run_enroll()
            self.assertEqual(result["error"]["code"], "machine-admission-mismatch")
            self.fx.identity[key] = old
        self.assertFalse(any(row[0] == "runtime-install" for row in self.fx.calls))

    def test_unknown_and_false_readiness_are_not_managed_ready(self):
        for key in self.fx.facts:
            old = self.fx.facts[key]
            for value in (False, None, "ready"):
                self.fx.facts[key] = value
                result = self.run_enroll()
                self.assertEqual(result["status"], "partial")
                self.assertEqual(result["managed"]["state"], "partial")
            self.fx.facts[key] = old

    def test_unsupported_original_entries_and_generic_managed_adapter_are_explicit(self):
        for row in adapters():
            capability = entry_capabilities(row.name)
            self.assertEqual(capability["original_ide"]["state"], "unsupported")
            self.assertEqual(capability["original_cli"]["state"], "unsupported")
            self.assertEqual(capability["managed_launch"]["state"], "supported")
            self.assertEqual(capability["existing_sessions"]["state"], "not-adopted")
        result = self.run_enroll("mcp")
        self.assertEqual(result["managed"]["state"], "unsupported")
        self.assertFalse(any(row[0] == "connect" for row in self.fx.calls))

    def test_browser_approval_is_retryable_same_command_without_secret_in_receipt(self):
        secret = "private-pkce-verifier"
        write(self.layout.root / "pending-link.json", {
            "verification_uri": "https://oc.test/link?user_code=PUBLIC",
            "expires_at": 123, "code_verifier": secret,
        })
        with patch.object(self.fx, "bootstrap", side_effect=EnrollmentError("browser-approval-required")):
            result = self.run_enroll()
        self.assertEqual(result["status"], "waiting-approval")
        self.assertIn("oc enroll --agent claude --managed --confirmed --code", result["continue_command"])
        self.assertNotIn(secret, json.dumps(result))
        self.assertEqual(self.run_enroll(code="BROWSER-CODE")["status"], "ready")

    def test_authenticated_metadata_ignores_human_and_provider_ambient_credentials(self):
        write(self.layout.root / "app-base-url", "https://oc.test")
        write(self.layout.root / "credentials/client-device", "machine-workload")
        class Opener:
            def open(inner, request, timeout):
                self.assertEqual(request.full_url, "https://oc.test/v1/account/enrollment-metadata")
                self.assertEqual(request.get_header("Authorization"), "Bearer machine-workload")
                return io.BytesIO(json.dumps({"schema": METADATA_SCHEMA}).encode())
        with patch.dict(os.environ, {"OC_TOKEN": "human-token", "OC_APP_BASE_URL": "https://wrong.test",
                                     "OC_OMNIGENT_SERVER_URL": "https://other-provider.test"}):
            authenticated_metadata(self.layout, opener=Opener())
            effects = CliEffects(ROOT / "distribution/cli/oc", self.layout)
        self.assertNotIn("OC_TOKEN", effects.environment)
        self.assertNotIn("OC_APP_BASE_URL", effects.environment)

    def test_oc_auth_failure_is_not_provider_ready(self):
        write(self.layout.root / "app-base-url", "https://oc.test")
        write(self.layout.root / "credentials/client-device", "revoked")
        class Rejected:
            def open(inner, request, timeout):
                raise urllib.error.HTTPError(request.full_url, 401, "Denied", {}, None)
        with self.assertRaisesRegex(EnrollmentError, "oc-authorization-rejected"):
            authenticated_metadata(self.layout, opener=Rejected())

    def test_runtime_link_uses_only_scoped_client_credential_and_exact_machine(self):
        write(self.layout.root / "app-base-url", "https://oc.test")
        write(self.layout.root / "credentials/client-device", "machine-workload")
        def transport(request, timeout):
            self.assertEqual(request.get_header("Authorization"), "Bearer machine-workload")
            self.assertEqual(json.loads(request.data), {
                "provider_host_ref": "host-1", "machine_ref": "machine://admitted-local"})
            return 200, json.dumps({"link": json.loads(request.data)}).encode()
        with patch.dict(os.environ, {"OC_TOKEN": "provider-or-human-token"}):
            link_runtime_host("host-1", "machine://admitted-local",
                              client_root=self.layout.root, transport=transport)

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

    def test_invalid_provider_url_and_native_readiness_do_not_pass(self):
        self.fx.provider["server_url"] = "https://human-token@provider.test"
        result = self.run_enroll()
        self.assertEqual(result["error"]["code"], "provider-address-invalid")
        self.assertFalse(any(row[0] == "connect" for row in self.fx.calls))

    def test_foreign_offline_provider_is_not_adopted_and_live_host_is_only_reused(self):
        effects = CliEffects(ROOT / "distribution/cli/oc", self.layout)
        with patch.object(effects.host, "_binary", return_value="/foreign/omnigent"), \
             patch.object(effects, "_run", return_value='{"daemons":[]}') as run:
            with self.assertRaisesRegex(EnrollmentError, "unowned-provider-installation-not-adopted"):
                effects.ensure_runtime("https://provider.test")
            run.assert_called_once_with(["omnigent", "status", "--json"], capture=True)
        live = {"daemons": [{"process": "online", "host_status": "online",
                            "server_url": "https://provider.test", "host_id": "host-existing"}]}
        with patch.object(effects.host, "_binary", return_value="/foreign/omnigent"), \
             patch.object(effects, "_run", return_value=json.dumps(live)) as run:
            self.assertEqual(effects.ensure_runtime("https://provider.test")["ownership"], "live-service-reuse-only")
            self.assertEqual(run.call_count, 1)
            with self.assertRaisesRegex(EnrollmentError, "unowned-provider-dependencies-not-modified"):
                effects.prepare("copilot")


class BootstrapIntegrationTests(unittest.TestCase):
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
_device_enroll https://oc.test copilot machine://one local "" "" "$HOME/exchange.json"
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

    def test_public_cli_scope_failure_has_no_install_side_effect(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="cli-enroll-", dir=SCRATCH) as directory:
            root = Path(directory)
            home = root / "home"
            home.mkdir()
            script = root / "oc"
            script.write_text((ROOT / "distribution/cli/oc").read_text())
            for arguments in (["--agent", "claude", "--managed"],
                              ["--agent", "codex", "--managed", "--confirmed", "--mcp-only"]):
                result = subprocess.run(["bash", str(script), "enroll", *arguments],
                                        env={**os.environ, "HOME": str(home)},
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 64)
                self.assertEqual(json.loads(result.stdout)["stage"], "consent")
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
  printf '{"principal_ref":"principal://owner","client_credential":"client-1","credential_label":"local-client","machine_ref":"%s"}\n' "$3" > "$7"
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
