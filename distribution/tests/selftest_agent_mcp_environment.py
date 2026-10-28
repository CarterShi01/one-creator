#!/usr/bin/env python3
"""The Runner gets OC's MCP credential from private state, or nothing at all.

Every case here is about a way the installer could hand out more authority than
intended, keep a secret where it can be read, or claim success it did not have:
an ambient Founder token standing in for the dedicated Hand, a symlinked
credential, an authority with embedded credentials, a restart that did not
actually carry the variables, a rollback that left the new file behind, and an
uninstall that orphaned the copy.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from distribution.client.agent_mcp_environment import (  # noqa: E402
    PASSTHROUGH_VALUE, PASSTHROUGH_VARIABLE, RECEIPT_SCHEMA, TOKEN_VARIABLE,
    URL_VARIABLE, AgentMcpEnvironment, AgentMcpEnvironmentError, main, mcp_url,
)
from distribution.client.state.layout import ClientLayout  # noqa: E402

TOKEN = "oc-mcp-secret-value-must-never-be-printed"
ENDPOINT = "https://studio.example.test"


class Systemctl:
    """A recording stand-in for `systemctl --user`."""

    def __init__(self, *, pid: int = 4321, fail: str | None = None,
                 load_state: str = "loaded") -> None:
        self.calls: list[list[str]] = []
        self.pid, self.fail, self.load_state = pid, fail, load_state

    def __call__(self, argv, **options):
        self.calls.append(list(argv))
        verb = argv[2]
        if verb == self.fail:
            raise subprocess.CalledProcessError(1, argv, output="", stderr="boom")
        if verb == "show" and "LoadState" in argv:
            return subprocess.CompletedProcess(argv, 0, self.load_state + "\n", "")
        if verb == "show":
            return subprocess.CompletedProcess(
                argv, 0, f"MainPID={self.pid}\nActiveState=active\n", "")
        return subprocess.CompletedProcess(argv, 0, "", "")

    @property
    def verbs(self) -> list[str]:
        return [call[2] for call in self.calls]


class AgentMcpEnvironmentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.root, ignore_errors=True))
        self.client = self.root / "client"
        self.config_home = self.root / "config"
        (self.client / "credentials" / "hands").mkdir(parents=True)
        self._private(self.client / "app-base-url", ENDPOINT)
        self._private(self.client / "credentials" / "hands" / "mcp", TOKEN)
        self._private(self.client / "credentials" / "index.json", json.dumps({
            "schema": "oc.client-credentials/1",
            "credentials": {"mcp": {"kind": "hand", "label": "mcp-abc123"}},
        }))
        os.chmod(self.client / "credentials", 0o700)
        unit = self.config_home / "systemd" / "user" / "omnigent-host.service"
        unit.parent.mkdir(parents=True)
        unit.write_text("[Service]\nExecStart=/bin/true\n")

    def _private(self, path: Path, body: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body + "\n")
        os.chmod(path, 0o600)
        return path

    def _environment(self, *, carries: bool = True, **kwargs) -> AgentMcpEnvironment:
        systemctl = kwargs.pop("systemctl", None) or Systemctl()
        self.systemctl = systemctl

        def environ(pid: int) -> bytes:
            if not carries:
                return b"HOME=/home/x\0"
            return b"\0".join([
                b"HOME=/home/x",
                URL_VARIABLE.encode() + b"=" + (ENDPOINT + "/mcp").encode(),
                TOKEN_VARIABLE.encode() + b"=" + TOKEN.encode(),
                PASSTHROUGH_VARIABLE.encode() + b"=" + PASSTHROUGH_VALUE.encode(),
            ])

        return AgentMcpEnvironment(
            layout=ClientLayout(self.client), config_home=self.config_home,
            run=systemctl, environ_reader=environ, **kwargs)

    # -- what gets written ------------------------------------------------

    def test_installs_private_files_and_exact_passthrough(self):
        environment = self._environment()
        receipt = environment.configure()
        self.assertTrue(receipt["reconciled"])
        self.assertFalse(receipt["needs_reconcile"])
        body = environment.environment_file.read_text()
        self.assertEqual(body.splitlines(), [
            f"{URL_VARIABLE}={ENDPOINT}/mcp",
            f"{TOKEN_VARIABLE}={TOKEN}",
            f"{PASSTHROUGH_VARIABLE}={URL_VARIABLE},{TOKEN_VARIABLE}",
        ])
        # Exactly the two names. A wildcard would export the whole Host env.
        self.assertEqual(PASSTHROUGH_VALUE, f"{URL_VARIABLE},{TOKEN_VARIABLE}")
        self.assertNotIn("*", body)
        for path in (environment.environment_file, environment.drop_in,
                     environment.receipt_path):
            self.assertEqual(oct(path.stat().st_mode & 0o777), "0o600", path)
        self.assertIn("EnvironmentFile=", environment.drop_in.read_text())
        verbs = self.systemctl.verbs
        self.assertLess(verbs.index("daemon-reload"), verbs.index("restart"))

    def test_drop_in_doubles_percent_in_the_path(self):
        # In a unit file `%` is a specifier; in the EnvironmentFile body it is
        # literal. The two encodings are deliberately different.
        root = self.root / "od%d"
        (root / "credentials" / "hands").mkdir(parents=True)
        for name in ("app-base-url", "credentials/index.json", "credentials/hands/mcp"):
            source = self.client / name
            self._private(root / name, source.read_text().rstrip("\n"))
        os.chmod(root / "credentials", 0o700)
        environment = self._environment()
        environment.layout = ClientLayout(root)
        environment.configure()
        self.assertIn("%%d", environment.drop_in.read_text())
        self.assertNotIn("%d\n", environment.drop_in.read_text())

    def test_values_systemd_would_reinterpret_are_refused_not_quoted(self):
        # Measured on systemd 249: inside an EnvironmentFile a double-quoted
        # value still expands $VAR, and a \" escape makes the unit fail to
        # start. So these are rejected at the door rather than encoded.
        for hostile in ('quote"inside', "back\\slash", "dollar$HOME",
                        "semi;colon", "tick`cmd`", "pipe|x", "hash#x", "sq'x"):
            with self.subTest(value=hostile):
                self._private(self.client / "credentials" / "hands" / "mcp", hostile)
                environment = self._environment()
                with self.assertRaises(AgentMcpEnvironmentError) as caught:
                    environment.configure()
                self.assertIn(caught.exception.code,
                              {"credential-missing", "value-unquotable"})
                self.assertFalse(environment.environment_file.exists())

    def test_percent_encoded_url_survives_unquoted(self):
        self._private(self.client / "app-base-url", "https://a.test/b%20c")
        environment = self._environment()
        environment.configure()
        self.assertIn(f"{URL_VARIABLE}=https://a.test/b%20c/mcp",
                      environment.environment_file.read_text())

    @unittest.skipUnless(os.path.exists("/run/systemd/system"), "needs systemd")
    def test_systemd_parses_the_rendered_file_back_exactly(self):
        """The encoding claim is measured against the real parser, not assumed."""
        from distribution.client.agent_mcp_environment import _environment_body
        import shutil
        if shutil.which("systemd-run") is None:
            self.skipTest("systemd-run is unavailable")
        url, token = "https://a.test/base/mcp", "oc-tok.en_68~value/+=AB"
        env_file = self.root / "probe.env"
        env_file.write_bytes(_environment_body(url, token))
        os.chmod(env_file, 0o600)
        out = self.root / "probe.out"
        result = subprocess.run(
            ["systemd-run", "--user", "--wait", "--collect", "-q",
             "-p", f"EnvironmentFile={env_file}", "/bin/bash", "-c",
             f'printf "%s\\n%s" "${TOKEN_VARIABLE}" "${PASSTHROUGH_VARIABLE}" > {out}'],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr[:300])
        self.assertEqual(out.read_text(), f"{token}\n{PASSTHROUGH_VALUE}")

    # -- fail closed ------------------------------------------------------

    def test_missing_mcp_hand_fails_closed(self):
        (self.client / "credentials" / "hands" / "mcp").unlink()
        with self.assertRaises(AgentMcpEnvironmentError) as caught:
            self._environment().configure()
        self.assertEqual(caught.exception.code, "credential-missing")
        self.assertFalse(self._environment().environment_file.exists())

    def test_unindexed_mcp_hand_fails_closed(self):
        self._private(self.client / "credentials" / "index.json", json.dumps({
            "schema": "oc.client-credentials/1", "credentials": {}}))
        with self.assertRaises(AgentMcpEnvironmentError) as caught:
            self._environment().configure()
        self.assertEqual(caught.exception.code, "credential-missing")

    def test_ambient_founder_token_and_base_url_are_not_substitutes(self):
        (self.client / "credentials" / "hands" / "mcp").unlink()
        (self.client / "app-base-url").unlink()
        for name, value in (("OC_TOKEN", "founder-token"),
                            ("OC_APP_BASE_URL", "https://ambient.example.test")):
            os.environ[name] = value
            self.addCleanup(os.environ.pop, name, None)
        with self.assertRaises(AgentMcpEnvironmentError):
            self._environment().configure()

    def test_legacy_catch_all_token_is_not_a_substitute(self):
        (self.client / "credentials" / "hands" / "mcp").unlink()
        self._private(self.client / "credentials" / "access-token", "legacy-token")
        with self.assertRaises(AgentMcpEnvironmentError) as caught:
            self._environment().configure()
        self.assertEqual(caught.exception.code, "credential-missing")

    def test_symlinked_credential_is_refused(self):
        credential = self.client / "credentials" / "hands" / "mcp"
        credential.unlink()
        elsewhere = self._private(self.root / "elsewhere", TOKEN)
        credential.symlink_to(elsewhere)
        with self.assertRaises(AgentMcpEnvironmentError):
            self._environment().configure()
        self.assertEqual(elsewhere.read_text().strip(), TOKEN)

    def test_group_readable_credential_is_refused(self):
        os.chmod(self.client / "credentials" / "hands" / "mcp", 0o640)
        with self.assertRaises(AgentMcpEnvironmentError):
            self._environment().configure()

    def test_credential_with_embedded_newline_is_refused(self):
        self._private(self.client / "credentials" / "hands" / "mcp", "head\nTAIL=evil")
        with self.assertRaises(AgentMcpEnvironmentError):
            self._environment().configure()

    def test_world_readable_credential_directory_is_refused(self):
        os.chmod(self.client / "credentials", 0o755)
        with self.assertRaises(AgentMcpEnvironmentError):
            self._environment().configure()

    def test_odd_authorities_are_refused(self):
        for endpoint in ("https://user:pw@studio.example.test",
                         "https://studio.example.test/?a=b",
                         "https://studio.example.test/#f",
                         "ftp://studio.example.test",
                         "https://",
                         "https://studio.example.test:99999"):
            with self.subTest(endpoint=endpoint):
                with self.assertRaises(AgentMcpEnvironmentError):
                    mcp_url(endpoint)
        self.assertEqual(mcp_url("https://a.test/base/"), "https://a.test/base/mcp")

    def test_missing_or_masked_service_is_refused(self):
        (self.config_home / "systemd/user/omnigent-host.service").unlink()
        with self.assertRaises(AgentMcpEnvironmentError) as caught:
            self._environment().configure()
        self.assertEqual(caught.exception.code, "service-missing")
        self.setUp()
        with self.assertRaises(AgentMcpEnvironmentError) as caught:
            self._environment(systemctl=Systemctl(load_state="masked")).configure()
        self.assertEqual(caught.exception.code, "service-masked")

    # -- apply, verify, roll back ----------------------------------------

    def test_restart_that_does_not_carry_the_variables_is_not_success(self):
        environment = self._environment(carries=False)
        with self.assertRaises(AgentMcpEnvironmentError) as caught:
            environment.configure()
        self.assertEqual(caught.exception.code, "not-reconciled")
        receipt = json.loads(environment.receipt_path.read_text())
        self.assertTrue(receipt["needs_reconcile"])
        self.assertFalse(receipt["reconciled"])

    def test_failed_restart_restores_the_previous_files(self):
        environment = self._environment(systemctl=Systemctl(fail="restart"))
        with self.assertRaises(AgentMcpEnvironmentError) as caught:
            environment.configure()
        self.assertEqual(caught.exception.code, "service-command-failed")
        self.assertFalse(environment.environment_file.exists())
        self.assertFalse(environment.drop_in.exists())

    def test_second_run_is_idempotent_and_does_not_restart(self):
        environment = self._environment()
        environment.configure()
        before = len(self.systemctl.calls)
        receipt = environment.configure()
        self.assertFalse(receipt["restarted"])
        self.assertNotIn("restart", self.systemctl.verbs[before:])

    def test_rotation_reapplies_once(self):
        environment = self._environment()
        environment.configure()
        self._private(self.client / "credentials" / "hands" / "mcp", TOKEN + "-rotated")
        before = len(self.systemctl.calls)
        environment.configure()
        self.assertEqual(self.systemctl.verbs[before:].count("restart"), 1)

    def test_unreconciled_receipt_is_reapplied_rather_than_assumed_healthy(self):
        environment = self._environment(carries=False)
        with self.assertRaises(AgentMcpEnvironmentError):
            environment.configure()
        healthy = self._environment()
        healthy.layout, healthy.config_home = environment.layout, environment.config_home
        self.assertTrue(healthy.configure()["restarted"])

    # -- removal ----------------------------------------------------------

    def test_remove_keeps_other_drop_ins_and_the_credential(self):
        environment = self._environment()
        environment.configure()
        foreign = environment.drop_in.with_name("90-operator.conf")
        foreign.write_text("[Service]\nNice=5\n")
        environment.remove()
        self.assertFalse(environment.drop_in.exists())
        self.assertFalse(environment.environment_file.exists())
        self.assertTrue(foreign.exists())
        self.assertTrue((self.client / "credentials" / "hands" / "mcp").exists())
        self.assertFalse(json.loads(environment.receipt_path.read_text())["configured"])

    def test_remove_is_idempotent(self):
        environment = self._environment()
        environment.configure()
        environment.remove()
        environment.remove()  # must not raise on an already-withdrawn install

    def test_leave_withdraws_the_copy(self):
        from distribution.client.omnigent_host import HostLifecycle
        environment = self._environment()
        environment.configure()
        state = self.root / "receipt.json"
        state.write_text(json.dumps({"schema": "oc.omnigent-host-install/1",
                                     "component": "omnigent-host"}))
        lifecycle = HostLifecycle(
            state_path=state, config_path=self.root / "config.json",
            binary_override=None,
            run=lambda *a, **k: subprocess.CompletedProcess(a[0] if a else [], 0, "", ""),
            agent_mcp=lambda: environment,
        )
        try:
            lifecycle.leave(None, force=True)
        except RuntimeError:
            pass  # uv may be absent here; the withdrawal happens before it.
        self.assertFalse(environment.drop_in.exists())
        self.assertFalse(environment.environment_file.exists())

    # -- no secret anywhere ----------------------------------------------

    def test_nothing_user_visible_contains_the_token(self):
        out, err = io.StringIO(), io.StringIO()
        os.environ["OC_CLIENT_HOME"] = str(self.client)
        self.addCleanup(os.environ.pop, "OC_CLIENT_HOME", None)
        environment = self._environment()
        with redirect_stdout(out), redirect_stderr(err):
            from distribution.client.agent_mcp_environment import summary
            print(summary(environment.configure()))
        receipt = environment.receipt_path.read_text()
        for text in (out.getvalue(), err.getvalue(), receipt):
            self.assertNotIn(TOKEN, text)
            self.assertNotIn(TOKEN[:12], text)
        self.assertNotIn("digest", receipt)
        self.assertEqual(json.loads(receipt)["schema"], RECEIPT_SCHEMA)
        self.assertEqual(json.loads(receipt)["credential_label"], "mcp-abc123")

    def test_cli_failure_path_keeps_private_state_out_of_stderr(self):
        (self.client / "credentials" / "hands" / "mcp").unlink()
        err = io.StringIO()
        with redirect_stderr(err):
            code = main(["--client-root", str(self.client), "--service-unit", "absent.service"])
        self.assertEqual(code, 1)
        self.assertNotIn(TOKEN, err.getvalue())
        self.assertNotIn(ENDPOINT, err.getvalue())

    def test_cli_help_names_both_verbs(self):
        for argv in (["--help"],):
            out = io.StringIO()
            with redirect_stdout(out), self.assertRaises(SystemExit):
                main(argv)
            self.assertIn("--remove", out.getvalue())
            self.assertIn("--service-unit", out.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
