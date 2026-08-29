#!/usr/bin/env python3
"""Session-scoped Agent create -> direct Host launch/message execution contract."""

from __future__ import annotations

from copy import deepcopy
from io import BytesIO
import hashlib
import json
from pathlib import Path
import tarfile
import tempfile
from unittest.mock import patch
from urllib.parse import urlsplit

import yaml

from hands.runner.oc_runner.drivers.omnigent import OmnigentDriver
from hands.runner.oc_runner.hands_client import OmnigentSessionClient, RuntimeUnavailable
from hands.runner.oc_runner.tool_policy import materialize


POLICY = {
    "version": 1, "filesystem": "workspace-write", "shell": True, "network": False,
    "derived_from": {
        "autonomy": "mode-a", "risk": "low", "intent": "build", "kind": "engineering",
    },
}
POLICY_REVISION = "oc-tool-policy/1:" + hashlib.sha256(json.dumps(
    POLICY, sort_keys=True, separators=(",", ":"),
).encode()).hexdigest()


def _bundle() -> tuple[bytes, str]:
    config = yaml.safe_dump({
        "spec_version": 1, "name": "oc_dev", "instructions": "AGENTS.md",
        "executor": {"type": "omnigent", "config": {
            "harness": "codex-native", "yolo": "false",
        }},
        "os_env": {"type": "caller_process", "cwd": ".", "sandbox": {
            "type": "linux_bwrap", "read_paths": ["."], "write_paths": ["."],
            "allow_network": False,
        }},
        "params": {"oc_policy_revision": POLICY_REVISION},
    }, sort_keys=False)
    instructions = "OC managed session Agent\n"
    output = BytesIO()
    with tarfile.open(fileobj=output, mode="w:gz") as archive:
        for name, value in (("config.yaml", config), ("AGENTS.md", instructions)):
            content = value.encode()
            info = tarfile.TarInfo(name)
            info.size = len(content)
            archive.addfile(info, BytesIO(content))
    canonical = ("config.yaml\0" + config + "AGENTS.md\0" + instructions).encode()
    return output.getvalue(), "omnigent-agent-spec/1:" + hashlib.sha256(canonical).hexdigest()


BUNDLE, SPEC_REVISION = _bundle()
BUNDLE_SHA256 = hashlib.sha256(BUNDLE).hexdigest()


class App:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def call(self, ref: str, arguments: dict) -> dict:
        self.calls.append((ref, deepcopy(arguments)))
        if ref == "hands/create-managed-session":
            return {"state": "bound", "binding": {
                "binding_id": "rtb_" + "a" * 32,
                "provider_session_ref": "sess_bundle", "revision": 1,
                "provider_agent_ref": "ag_session", "provider_agent_version": 1,
                "agent_bundle_sha256": BUNDLE_SHA256,
                "agent_spec_revision": SPEC_REVISION,
                "policy_revision": POLICY_REVISION,
            }}
        if ref == "hands/interrupt-managed-session":
            return {"binding": {"revision": 2}}
        raise AssertionError(ref)


class Provider:
    def __init__(self, *, lose_launch=False, lose_message=False,
                 wrong_launch_receipt=False) -> None:
        self.runner_id = ""
        self.workspace = ""
        self.user_messages: list[str] = []
        self.events = 0
        self.snapshots = 0
        self.lose_launch = lose_launch
        self.lose_message = lose_message
        self.wrong_launch_receipt = wrong_launch_receipt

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
        if path == "/v1/sessions/sess_bundle/agent":
            return 200, b'{"id":"ag_session","version":1,"harness":"codex-native"}'
        if path == "/v1/sessions/sess_bundle/agent/contents":
            return 200, BUNDLE
        if path == "/v1/sessions/sess_bundle" and method == "GET":
            self.snapshots += 1
            status = "running" if self.user_messages and self.snapshots < 5 else "idle"
            return 200, json.dumps({
                "id": "sess_bundle", "status": status,
                "runner_id": self.runner_id or None,
                "host_id": "host_core" if self.runner_id else None,
                "workspace": self.workspace or None,
                "harness": "codex-native" if self.runner_id else None,
                "pending_elicitations": [],
            }).encode()
        if path == "/v1/hosts/host_core/runners" and method == "POST":
            body = json.loads(raw or b"{}")
            assert body == {"session_id": "sess_bundle", "workspace": "/srv/demo"}
            self.runner_id, self.workspace = "runner_session", body["workspace"]
            if self.lose_launch:
                self.lose_launch = False
                raise OSError("response lost after atomic bind")
            receipt_id = "runner_other" if self.wrong_launch_receipt else "runner_session"
            return 200, json.dumps({
                "runner_id": receipt_id, "status": "launching",
            }).encode()
        if path == "/v1/sessions/sess_bundle/events" and method == "POST":
            body = json.loads(raw or b"{}")
            assert body["type"] == "message"
            self.user_messages.append(body["data"]["content"][0]["text"])
            self.events += 1
            if self.lose_message:
                self.lose_message = False
                raise OSError("response lost after durable item")
            return 202, b'{"queued":true,"item_id":"item_1"}'
        if path == "/v1/sessions/sess_bundle/items":
            rows = [{
                "type": "message", "data": {"role": "user", "content": [
                    {"type": "input_text", "text": value},
                ]},
            } for value in self.user_messages]
            if self.user_messages:
                rows.append({
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": "bundle tests pass"}],
                })
            return 200, json.dumps({"data": rows}).encode()
        raise AssertionError((method, path))


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-session-bundle-") as directory:
        token = Path(directory) / "token"
        token.write_text("runtime-token", encoding="utf-8")
        token.chmod(0o600)
        cfg = {
            "hands": {
                "enabled": True, "agent_mode": "session-bundle",
                "server_url": "https://runtime.test", "token_file": str(token),
                "provider_host_ref": "host_core", "provider_harness": "codex-native",
                "projects": ["demo"], "observe_seconds": 0.01,
                "stream_wait_seconds": 1, "max_run_seconds": 30,
            },
            "runlog": {"dir": directory},
        }
        card = {
            "id": "1", "board": "demo/unit", "project": "demo", "run_id": "flow-1",
            "_runner_id": "runner-1#prefect:flow-1", "assignee": "dev",
            "title": "Run tests", "workdir": "/srv/demo",
        }
        card["_tool_policy"] = materialize(POLICY, cfg, "codex-omnigent")
        context = {
            "context": {"subject_ref": "workitem://wi_1", "guide": {"text": "ctx"}},
            "subject": {"workitem_ref": "workitem://wi_1"},
        }
        checkpoints: list[dict] = []
        card["_checkpoint_fn"] = lambda state, **values: checkpoints.append(
            {"state": state, **deepcopy(values)}
        ) or checkpoints[-1]
        app = App()
        provider = Provider(lose_launch=True, lose_message=True)
        driver = OmnigentDriver("codex-omnigent", "codex")
        assert driver.configured(cfg)
        invalid_orchestration = deepcopy(cfg)
        invalid_orchestration["hands"]["orchestration"] = {
            "enabled": True, "developer_role_ref": "agent://dev",
            "reviewer_role_ref": "agent://dev", "fixer_role_ref": "agent://fixer",
            "max_fixer_rounds": 1, "session_attempts": 2,
        }
        assert driver.configured(invalid_orchestration) is False
        invalid_retention = deepcopy(cfg)
        invalid_retention["hands"]["orchestration"] = {
            "enabled": True, "developer_role_ref": "agent://dev",
            "reviewer_role_ref": "agent://reviewer",
            "fixer_role_ref": "agent://fixer", "max_fixer_rounds": 1,
            "session_attempts": 2, "retention": "delete",
        }
        assert driver.configured(invalid_retention) is False
        with patch("hands.runner.oc_runner.drivers.omnigent.OmnigentSessionClient") as client:
            client.side_effect = lambda runtime: OmnigentSessionClient(runtime, transport=provider)
            result = driver.run(card, context, cfg, app)
        assert result["sig"] == "done" and result["summary"] == "bundle tests pass"
        assert provider.events == 1, "lost event acknowledgement must reconcile, never replay"
        create = app.calls[0]
        assert create[0] == "hands/create-managed-session"
        assert create[1]["provider_agent_ref"] is None
        assert create[1]["workitem_ref"] == "workitem://wi_1"
        assert create[1]["policy_revision"] == POLICY_REVISION
        assert create[1]["filesystem_ceiling"] == "workspace-write"
        assert "initial_message" not in create[1] and "workspace" not in create[1]
        final_handle = checkpoints[-1]["external_handle"]
        assert final_handle["initial_message_state"] == "committed"
        assert final_handle["provider_runner_ref"] == "runner_session"

        # A Prefect resume re-attests and reconciles direct state; it neither
        # calls OC create again nor launches/sends a duplicate.
        resumed = deepcopy(card)
        resumed["_checkpoint"] = {"external_handle": deepcopy(final_handle)}
        resumed["_checkpoint_fn"] = card["_checkpoint_fn"]
        resume_app = App()
        with patch("hands.runner.oc_runner.drivers.omnigent.OmnigentSessionClient") as client:
            client.side_effect = lambda runtime: OmnigentSessionClient(runtime, transport=provider)
            result = driver.run(resumed, context, cfg, resume_app)
        assert result["sig"] == "done" and resume_app.calls == [] and provider.events == 1

        # Once the durable first-turn receipt is committed, later human steering
        # in Workbench is legitimate Session truth and must not be mistaken for
        # a duplicate initial dispatch.
        provider.user_messages.append("manual Workbench steer")
        with patch("hands.runner.oc_runner.drivers.omnigent.OmnigentSessionClient") as client:
            client.side_effect = lambda runtime: OmnigentSessionClient(runtime, transport=provider)
            result = driver.run(resumed, context, cfg, App())
        assert result["sig"] == "done" and provider.events == 1

        # A crash after the durable pre-send checkpoint but before transport is
        # intentionally fail-closed: fixed upstream has no event idempotency key.
        empty = Provider()
        empty.runner_id, empty.workspace = "runner_session", "/srv/demo"
        uncertain = deepcopy(card)
        uncertain["_checkpoint"] = {"external_handle": {
            **deepcopy(final_handle), "initial_message_state": "dispatching",
        }}
        uncertain["_checkpoint_fn"] = card["_checkpoint_fn"]
        with patch("hands.runner.oc_runner.drivers.omnigent.OmnigentSessionClient") as client:
            client.side_effect = lambda runtime: OmnigentSessionClient(runtime, transport=empty)
            result = driver.run(uncertain, context, cfg, App())
        assert result["sig"] == "blocked"
        assert result["reason"] == "runtime.initial_message.outcome_unknown"
        assert empty.events == 0

        # A syntactically valid launch receipt is not trusted over Session
        # authority.  Success and response-loss recovery use the same
        # runner/Host/workspace attestation.
        mismatch = Provider(wrong_launch_receipt=True)
        direct = OmnigentSessionClient(cfg["hands"], transport=mismatch)
        try:
            direct.ensure_runner(
                "sess_bundle", host_ref="host_core", workspace="/srv/demo",
            )
        except RuntimeUnavailable as error:
            assert "authoritative Session" in str(error)
        else:
            raise AssertionError("mismatched launch receipt must fail closed")


if __name__ == "__main__":
    check()
    print("Omnigent session bundle: atomic Agent, direct launch/message, crash fence pass")
