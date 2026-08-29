#!/usr/bin/env python3
"""Runner materializes only real Gateway toolsets under the lane ceiling."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner.oc_runner.tool_policy import materialize, narrow_filesystem


def policy_revision(value: dict) -> str:
    raw = __import__("json").dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return "oc-tool-policy/1:" + __import__("hashlib").sha256(raw).hexdigest()


def main() -> int:
    automation = {
        "version": 1, "filesystem": "workspace-write", "shell": True,
        "network": False, "derived_from": {"kind": "automation"},
    }
    receipt = materialize(automation, {"gateway": {}}, "hermes-acp")
    assert receipt["effective"]["toolsets"] == ["file", "terminal"]
    assert "oc-app-runner" not in receipt["effective"]["toolsets"]

    narrowed = materialize(
        automation, {"gateway": {"toolsets": ["file"]}}, "hermes-acp"
    )
    assert narrowed["effective"]["toolsets"] == ["file"]

    read_only = {**automation, "filesystem": "read-only", "shell": False}
    assert materialize(read_only, {"gateway": {}}, "hermes-acp")["effective"]["toolsets"] == []

    revision = "omnigent-agent-spec/1:" + "a" * 64
    runtime = {
        "runtime": {
            "provider_agent_version": 3, "agent_spec_revision": revision,
            "agent_bundle_sha256": "b" * 64,
            "agent_policy_revision": policy_revision(automation),
            "agent_policy": {**automation},
        }
    }
    native = materialize(automation, runtime, "codex-omnigent")
    assert native["enforcement"] == "native"
    assert native["effective"]["agent_spec_revision"] == revision
    assert native["effective"]["provider_agent_version"] == 3

    strict_policy = {
        **automation, "filesystem": "read-only", "shell": True,
        "network": False,
    }
    stricter = materialize(automation, {
        "runtime": {
            "provider_agent_version": 4, "agent_spec_revision": revision,
            "agent_bundle_sha256": "c" * 64,
            "agent_policy_revision": policy_revision(strict_policy),
            "agent_policy": strict_policy,
        }
    }, "codex-omnigent")
    assert stricter["enforcement"] == "native"
    assert stricter["degradations"] == ["agent-spec-filesystem-narrowed"]

    impossible_policy = {**strict_policy, "shell": False}
    impossible = materialize(automation, {"runtime": {
        "provider_agent_version": 4, "agent_spec_revision": revision,
        "agent_bundle_sha256": "c" * 64,
        "agent_policy_revision": policy_revision(impossible_policy),
        "agent_policy": impossible_policy,
    }}, "codex-omnigent")
    assert impossible["enforcement"] == "denied"
    assert "agent-policy-native-shell-must-be-true" in impossible["degradations"]

    wider = materialize(read_only, runtime, "codex-omnigent")
    assert wider["enforcement"] == "denied"
    assert wider["effective"]["denied_reason"] == "agent-spec-exceeds-card-policy"
    assert "agent-spec-shell-exceeds-card-policy" in wider["degradations"]

    missing = materialize(automation, {"runtime": {}}, "codex-omnigent")
    assert missing["enforcement"] == "denied"
    assert missing["effective"]["denied_reason"] == "runtime-agent-attestation-invalid"

    bundled = materialize(automation, {
        "runtime": {"agent_mode": "session-bundle"},
    }, "codex-omnigent")
    assert bundled["enforcement"] == "native"
    assert bundled["effective"]["kind"] == "omnigent-session-agent-spec"
    assert bundled["effective"]["agent_policy_revision"] == policy_revision(automation)
    reviewer = narrow_filesystem(bundled)
    assert reviewer["effective"]["policy"]["filesystem"] == "read-only"
    assert reviewer["effective"]["agent_policy_revision"] == policy_revision({
        **automation, "filesystem": "read-only",
    })
    assert reviewer["effective_digest"] != bundled["effective_digest"]
    assert bundled["effective"]["policy"]["filesystem"] == "workspace-write"
    bundled_denied = materialize(read_only, {
        "runtime": {"agent_mode": "session-bundle"},
    }, "codex-omnigent")
    assert bundled_denied["enforcement"] == "denied"
    assert bundled_denied["effective"]["denied_reason"] == "agent-spec-exceeds-card-policy"
    print("Runner tool policy: ACP ceilings and Omnigent AgentSpec attestations pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
