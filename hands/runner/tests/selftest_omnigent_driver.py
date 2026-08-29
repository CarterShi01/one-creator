#!/usr/bin/env python3
"""Omnigent Runner keeps CRUD in OC and live Session traffic direct."""

from __future__ import annotations

import json
import hashlib
from io import BytesIO
import os
from pathlib import Path
import tempfile
import tarfile
import time
from unittest.mock import patch
from urllib.parse import urlsplit

import yaml

from hands.runner.oc_runner.drivers.omnigent import OmnigentDriver
from hands.runner.oc_runner.prefect_flow import _runtime_wait_resume_input
from hands.runner.oc_runner.hands_client import (
    OmnigentSessionClient, RuntimeUnauthorized, RuntimeUnavailable,
)
from hands.runner.oc_runner.tool_policy import materialize


AGENT_POLICY = {
    "version": 1, "filesystem": "workspace-write", "shell": True,
    "network": False,
    "derived_from": {
        "autonomy": "mode-a", "risk": "low",
        "intent": "build", "kind": "engineering",
    },
}
POLICY_REVISION = "oc-tool-policy/1:" + hashlib.sha256(json.dumps(
    AGENT_POLICY, sort_keys=True, separators=(",", ":"),
).encode()).hexdigest()


def agent_contents(policy_revision=POLICY_REVISION) -> tuple[str, str]:
    config = yaml.safe_dump({
        "spec_version": 1, "name": "oc_codex", "instructions": "AGENTS.md",
        "executor": {"type": "omnigent", "config": {
            "harness": "codex-native", "yolo": "false",
        }},
        "os_env": {"type": "caller_process", "cwd": ".", "sandbox": {
            "type": "linux_bwrap", "read_paths": ["."], "write_paths": ["."],
            "allow_network": False,
        }},
        "params": {"oc_policy_revision": policy_revision},
    }, sort_keys=False)
    return config, "OC managed\n"


def agent_spec_revision(policy_revision=POLICY_REVISION) -> str:
    config, instructions = agent_contents(policy_revision)
    canonical = ("config.yaml\0" + config + "AGENTS.md\0" + instructions).encode()
    return "omnigent-agent-spec/1:" + hashlib.sha256(canonical).hexdigest()


def agent_bundle(policy_revision=POLICY_REVISION) -> bytes:
    config, instructions = agent_contents(policy_revision)
    output = BytesIO()
    with tarfile.open(fileobj=output, mode="w:gz") as archive:
        for name, content in (
            ("config.yaml", config.encode()), ("AGENTS.md", instructions.encode()),
        ):
            info = tarfile.TarInfo(name)
            info.size = len(content)
            archive.addfile(info, BytesIO(content))
    return output.getvalue()


BUNDLE = agent_bundle()
AGENT_SPEC_REVISION = agent_spec_revision()


class App:
    def __init__(self):
        self.calls = []

    def call(self, ref, arguments):
        self.calls.append((ref, dict(arguments)))
        if ref == "hands/create-managed-session":
            return {"state": "bound", "binding": {
                "binding_id": "rtb_" + "a" * 32,
                "provider_session_ref": "sess_1", "revision": 1,
            }}
        if ref == "hands/managed-session-get":
            raise AssertionError("live Session observation must not traverse OC App")
        if ref == "hands/interrupt-managed-session":
            return {"binding": {"revision": 2}}
        raise AssertionError(ref)


class Provider:
    def __init__(self, *, elicitation=False, agent_version=3, bundle=BUNDLE):
        self.snapshots = 0
        self.elicitation = elicitation
        self.agent_version = agent_version
        self.bundle = bundle
        self.resolutions = []

    def __call__(self, method, url, headers, timeout, raw):
        del timeout
        assert headers["Authorization"] == "Bearer runtime-token"
        path = urlsplit(url).path
        if path == "/health":
            return 200, b'{"status":"ok"}'
        if path == "/v1/hosts/host_core":
            return 200, json.dumps({
                "host_id": "host_core", "status": "online",
                "configured_harnesses": {"codex-native": True},
            }).encode()
        if path == "/v1/agents":
            return 200, json.dumps({"data": [{
                "id": "agent_codex", "version": self.agent_version,
                "harness": "codex-native",
            }]}).encode()
        if path == "/v1/sessions/sess_1/agent":
            return 200, json.dumps({
                "id": "agent_codex", "version": self.agent_version,
                "harness": "codex-native",
            }).encode()
        if path == "/v1/sessions/sess_1/agent/contents":
            return 200, self.bundle
        if path == "/v1/sessions/sess_1" and method == "GET":
            self.snapshots += 1
            if self.elicitation and self.snapshots == 1:
                return 200, json.dumps({
                    "status": "waiting", "pending_elicitations": [{
                        "elicitation_id": "el_1", "mode": "binary",
                        "params": {"message": "Approve tests?"},
                    }],
                }).encode()
            return 200, json.dumps({
                "status": "running" if self.snapshots == 1 else "idle",
                "host_id": "host_core", "harness": "codex-native",
                "pending_elicitations": [],
            }).encode()
        if path == "/v1/sessions/sess_1/items":
            return 200, json.dumps({"data": [{
                "role": "assistant", "content": [{"type": "output_text", "text": "tests pass"}],
            }]}).encode()
        if path.endswith("/elicitations/el_1/resolve"):
            self.resolutions.append(json.loads(raw or b"{}"))
            self.elicitation = False
            self.snapshots = 1
            return 202, b"{}"
        raise AssertionError((method, path))


def check() -> None:
    def stream_transport(url, headers, timeout):
        assert url.endswith("/v1/sessions/sess_1/stream")
        assert headers["Authorization"] == "Bearer runtime-token"
        assert timeout == 7
        return 200, "text/event-stream; charset=utf-8", [
            b"event: session.heartbeat\n", b'data: {"type":"session.heartbeat"}\n', b"\n",
            b"event: session.status\n", b'data: {"type":"session.status",\n',
            b'data: "status":"idle"}\n', b"\n",
        ]

    checkpoint = {
        "state": "waiting_human", "pending_request_id": "omnigent:sess_1:el_1",
        "external_handle": {"provider": "omnigent", "provider_session_ref": "sess_1"},
    }
    assert _runtime_wait_resume_input(
        checkpoint, {"status": "waiting", "pending_elicitations": [{"id": "el_1"}]},
    ) is None
    external = _runtime_wait_resume_input(
        checkpoint, {"status": "running", "pending_elicitations": []},
    )
    assert external["option_kind"] == "resolved_external"
    assert _runtime_wait_resume_input(checkpoint, None, gone=True)["option_kind"] == "session_gone"
    with tempfile.TemporaryDirectory(prefix="oc-omnigent-driver-") as directory:
        token = Path(directory) / "token"
        token.write_text("runtime-token", encoding="utf-8")
        token.chmod(0o600)
        cfg = {
            "hands": {
                "enabled": True, "server_url": "https://runtime.test",
                "token_file": str(token), "provider_agent_ref": "agent_codex",
                "provider_agent_version": 3,
                "agent_spec_revision": AGENT_SPEC_REVISION,
                "agent_bundle_sha256": hashlib.sha256(BUNDLE).hexdigest(),
                "agent_policy_revision": POLICY_REVISION,
                "agent_policy": AGENT_POLICY,
                "provider_host_ref": "host_core", "provider_harness": "codex-native",
                "projects": ["demo"],
                "observe_seconds": 0.01, "max_run_seconds": 30,
            },
            "runlog": {"dir": directory},
        }
        from hands.runner.oc_runner.hands_client import OmnigentSessionClient
        stream_client = OmnigentSessionClient(
            cfg["hands"], transport=Provider(), stream_transport=stream_transport,
        )
        assert stream_client.wait_for_signal("sess_1", timeout_seconds=7)["status"] == "idle"
        card = {
            "id": "1", "board": "demo/unit", "project": "demo", "run_id": "flow-1",
            "_runner_id": "runner-1#prefect:flow-1", "assignee": "dev", "title": "Run tests",
            "workdir": "/remote/work/demo",
        }
        card["_tool_policy"] = materialize(
            {"version": 1, "filesystem": "workspace-write", "shell": True,
             "network": False}, cfg, "codex-omnigent",
        )
        app = App()
        provider = Provider()
        driver = OmnigentDriver("codex-omnigent", "codex")
        assert driver.configured(cfg) is True
        bad_revision_cfg = json.loads(json.dumps(cfg))
        bad_revision_cfg["hands"]["agent_policy_revision"] = (
            "oc-tool-policy/1:" + "f" * 64
        )
        assert driver.configured(bad_revision_cfg) is False
        from hands.runner.oc_runner.hands_client import OmnigentSessionClient
        assert OmnigentSessionClient(
            cfg["hands"], transport=Provider(),
        ).placement_health(
            host_ref="host_core", harness_ref="codex-native",
            agent_ref="agent_codex", agent_version=3,
        )["agent_available"] is True
        try:
            OmnigentSessionClient(
                cfg["hands"], transport=Provider(),
            ).placement_health(
                host_ref="host_core", harness_ref="codex-native",
                agent_ref="agent_codex", agent_version=2,
            )
        except RuntimeUnavailable as error:
            assert "version disagrees" in str(error)
        else:
            raise AssertionError("a stale AgentSpec deployment receipt must fail readiness")
        assert OmnigentSessionClient(
            cfg["hands"], transport=Provider(),
        ).bound_agent_health(
            "sess_1", agent_ref="agent_codex", harness_ref="codex-native",
            agent_version=3, agent_bundle_sha256=hashlib.sha256(BUNDLE).hexdigest(),
            agent_spec_revision=AGENT_SPEC_REVISION,
            agent_policy_revision=POLICY_REVISION, agent_policy=AGENT_POLICY,
        )["agent_version"] == 3
        with patch("hands.runner.oc_runner.drivers.omnigent.OmnigentSessionClient") as client:
            from hands.runner.oc_runner.hands_client import OmnigentSessionClient
            client.side_effect = lambda runtime: OmnigentSessionClient(runtime, transport=provider)
            result = driver.run(dict(card), {"context": "card context"}, cfg, app)
        assert result["sig"] == "done" and result["summary"] == "tests pass"
        create = app.calls[0]
        assert create[0] == "hands/create-managed-session"
        assert create[1]["workspace"] == "/remote/work/demo"
        assert create[1]["executor_kind"] == "codex-native"
        assert "card context" in create[1]["initial_message"]
        assert not any("initial_message" in args for ref, args in app.calls[1:])

        denied_card = dict(card)
        denied_card["_tool_policy"] = materialize(
            {"version": 1, "filesystem": "read-only", "shell": False,
             "network": False}, cfg, "codex-omnigent",
        )
        denied_app = App()
        try:
            driver.run(denied_card, {"context": "ctx"}, cfg, denied_app)
        except Exception as error:  # exact public failure text is the contract
            assert str(error) == "runtime.policy.not_enforced"
        else:
            raise AssertionError("a wider deployed AgentSpec must fail before Session CRUD")
        assert denied_app.calls == []

        stale_card = dict(card)
        stale_card["_tool_policy"] = json.loads(json.dumps(card["_tool_policy"]))
        stale_card["_tool_policy"]["effective"]["policy"]["network"] = True
        stale_app = App()
        try:
            driver.run(stale_card, {"context": "ctx"}, cfg, stale_app)
        except Exception as error:
            assert str(error) == "runtime.policy.not_enforced"
        else:
            raise AssertionError("a frozen receipt must match the current deployment attestation")
        assert stale_app.calls == []

        changed_provider = Provider(agent_version=4)
        changed_app = App()
        with patch("hands.runner.oc_runner.drivers.omnigent.OmnigentSessionClient") as client:
            from hands.runner.oc_runner.hands_client import OmnigentSessionClient
            client.side_effect = lambda runtime: OmnigentSessionClient(
                runtime, transport=changed_provider,
            )
            changed = driver.run(dict(card), {"context": "ctx"}, cfg, changed_app)
        assert changed["reason"] == "runtime.session.agent_attestation_failed"
        assert [ref for ref, _ in changed_app.calls] == [
            "hands/create-managed-session", "hands/interrupt-managed-session",
        ]

        wrong_policy_bundle = agent_bundle("oc-tool-policy/1:" + "f" * 64)
        wrong_policy_cfg = json.loads(json.dumps(cfg))
        wrong_policy_cfg["hands"]["agent_bundle_sha256"] = hashlib.sha256(
            wrong_policy_bundle,
        ).hexdigest()
        wrong_policy_cfg["hands"]["agent_spec_revision"] = agent_spec_revision(
            "oc-tool-policy/1:" + "f" * 64,
        )
        wrong_policy_card = dict(card)
        wrong_policy_card["_tool_policy"] = materialize(
            {"version": 1, "filesystem": "workspace-write", "shell": True,
             "network": False}, wrong_policy_cfg, "codex-omnigent",
        )
        changed_app = App()
        with patch("hands.runner.oc_runner.drivers.omnigent.OmnigentSessionClient") as client:
            from hands.runner.oc_runner.hands_client import OmnigentSessionClient
            client.side_effect = lambda runtime: OmnigentSessionClient(
                runtime, transport=Provider(bundle=wrong_policy_bundle),
            )
            changed = driver.run(
                wrong_policy_card, {"context": "ctx"}, wrong_policy_cfg, changed_app,
            )
        assert changed["reason"] == "runtime.session.agent_attestation_failed"
        assert [ref for ref, _ in changed_app.calls] == [
            "hands/create-managed-session", "hands/interrupt-managed-session",
        ]

        changed_bundle = Provider(bundle=b"unexpected-bundle")
        changed_app = App()
        with patch("hands.runner.oc_runner.drivers.omnigent.OmnigentSessionClient") as client:
            from hands.runner.oc_runner.hands_client import OmnigentSessionClient
            client.side_effect = lambda runtime: OmnigentSessionClient(
                runtime, transport=changed_bundle,
            )
            changed = driver.run(dict(card), {"context": "ctx"}, cfg, changed_app)
        assert changed["reason"] == "runtime.session.agent_attestation_failed"
        assert [ref for ref, _ in changed_app.calls] == [
            "hands/create-managed-session", "hands/interrupt-managed-session",
        ]

        checkpoints = []
        provider = Provider(elicitation=True)
        waiting_card = dict(card)
        waiting_card["_checkpoint_fn"] = lambda state, **values: checkpoints.append(
            {"state": state, **values}
        ) or checkpoints[-1]
        app = App()
        with patch("hands.runner.oc_runner.drivers.omnigent.OmnigentSessionClient") as client:
            from hands.runner.oc_runner.hands_client import OmnigentSessionClient
            client.side_effect = lambda runtime: OmnigentSessionClient(runtime, transport=provider)
            waiting = driver.run(waiting_card, {"context": "ctx"}, cfg, app)
        assert waiting["hitl_request"]["source"] == "omnigent"
        checkpoint = checkpoints[-1]
        resumed_card = dict(card)
        resumed_card["_checkpoint"] = {
            "external_handle": checkpoint["external_handle"],
            "pending_request_id": checkpoint["pending_request_id"],
            "pending_answer": {"request_id": checkpoint["pending_request_id"],
                               "option_kind": "allow_once", "text": ""},
        }
        with patch("hands.runner.oc_runner.drivers.omnigent.OmnigentSessionClient") as client:
            from hands.runner.oc_runner.hands_client import OmnigentSessionClient
            client.side_effect = lambda runtime: OmnigentSessionClient(runtime, transport=provider)
            resumed = driver.run(resumed_card, {"context": "ctx"}, cfg, app)
        assert resumed["sig"] == "done"
        assert provider.resolutions == [{"action": "accept"}]
        assert sum(ref == "hands/create-managed-session" for ref, _ in app.calls) == 1

        mismatch_card = dict(card)
        mismatch_card["_checkpoint"] = {
            "external_handle": checkpoint["external_handle"],
            "pending_request_id": checkpoint["pending_request_id"],
            "pending_answer": {"request_id": "omnigent:sess_1:stale",
                               "option_kind": "allow_once", "text": ""},
        }
        with patch("hands.runner.oc_runner.drivers.omnigent.OmnigentSessionClient") as client:
            from hands.runner.oc_runner.hands_client import OmnigentSessionClient
            client.side_effect = lambda runtime: OmnigentSessionClient(runtime, transport=provider)
            mismatch = driver.run(mismatch_card, {"context": "ctx"}, cfg, app)
        assert mismatch["reason"] == "runtime.hitl.answer_request_mismatch"
        assert provider.resolutions == [{"action": "accept"}]

        # Runner may share the upstream CLI's per-Server credential store.  A
        # near-expiry token is refreshed under auth_tokens.lock and the whole
        # map is atomically replaced, preserving credentials for other Servers.
        auth_file = Path(directory) / "auth_tokens.json"
        auth_file.write_text(json.dumps({
            "https://runtime.test": {
                "token": "expired-token", "user_id": "runner@example.test",
                "expires_at": time.time() - 1, "refresh_token": "refresh-1",
            },
            "https://other.test": {
                "token": "other-token", "user_id": "other@example.test",
                "expires_at": time.time() + 3600,
            },
        }), encoding="utf-8")
        auth_file.chmod(0o600)
        refresh_calls = []

        def oauth_transport(method, url, headers, timeout, raw):
            del timeout
            refresh_calls.append((method, url))
            assert headers["Content-Type"] == "application/x-www-form-urlencoded"
            assert raw == b"grant_type=refresh_token&refresh_token=refresh-1"
            return 200, json.dumps({
                "access_token": "refreshed-token", "refresh_token": "refresh-2",
                "token_type": "Bearer", "expires_in": 3600,
            }).encode()

        def refreshed_provider(method, url, headers, timeout, raw):
            del method, url, timeout, raw
            assert headers["Authorization"] == "Bearer refreshed-token"
            return 200, b'{"status":"ok"}'

        refresh_client = OmnigentSessionClient({
            "server_url": "https://runtime.test", "auth_file": str(auth_file),
        }, transport=refreshed_provider, oauth_transport=oauth_transport)
        assert refresh_client.health()["status"] == "ok"
        assert refresh_client.health()["status"] == "ok"
        assert refresh_calls == [("POST", "https://runtime.test/oauth/token")]
        persisted = json.loads(auth_file.read_text(encoding="utf-8"))
        assert persisted["https://runtime.test"]["token"] == "refreshed-token"
        assert persisted["https://runtime.test"]["refresh_token"] == "refresh-2"
        assert persisted["https://other.test"]["token"] == "other-token"
        assert auth_file.stat().st_mode & 0o777 == 0o600
        assert (Path(directory) / "auth_tokens.lock").stat().st_mode & 0o777 == 0o600

        try:
            OmnigentSessionClient({
                "server_url": "https://missing.test", "auth_file": str(auth_file),
            }, transport=refreshed_provider).health()
        except RuntimeUnauthorized as error:
            assert "no login grant" in str(error)
        else:
            raise AssertionError("credential lookup must use the exact normalized Server URL")
        try:
            OmnigentSessionClient({
                "server_url": "https://runtime.test", "auth_file": str(auth_file),
                "token_file": str(token),
            })
        except RuntimeUnauthorized:
            pass
        else:
            raise AssertionError("multiple credential sources must fail closed")


if __name__ == "__main__":
    check()
    print("Omnigent Runner: OC CRUD, direct snapshot/HITL, checkpoint resume pass")
