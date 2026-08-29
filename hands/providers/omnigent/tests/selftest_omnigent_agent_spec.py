#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import tempfile

import yaml


SCRIPT = Path(__file__).resolve().parents[1] / "operations" / "omnigent-agent-spec.py"
spec = importlib.util.spec_from_file_location("oc_omnigent_agent_spec", SCRIPT)
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)


def request(shell=True):
    return {
        "schema": "oc.omnigent-agent-spec-request/1",
        "name": "oc_codex_builder", "role_ref": "agent://developer",
        "harness": "codex-native", "sandbox_type": "linux_bwrap",
        "project_ref": "project://one-creator", "reasoning_effort": "high",
        "tool_policy": {
            "version": 1, "filesystem": "workspace-write", "shell": shell,
            "network": False, "derived_from": {
                "autonomy": "mode-a", "risk": "low",
                "intent": "build", "kind": "engineering",
            },
        },
    }


with tempfile.TemporaryDirectory(prefix="oc-agent-spec-materializer-") as directory:
    root = Path(directory)
    source = root / "request.yaml"
    source.write_text(yaml.safe_dump(request(), sort_keys=False), encoding="utf-8")
    output = root / "agents" / "oc_codex_builder"
    assert module.materialize(source.resolve(), output.resolve()) == "materialized"
    assert module.materialize(source.resolve(), output.resolve()) == "noop"
    assert module.verify_materialized(output.resolve()) == "verified"
    assert {
        path.relative_to(output).as_posix() for path in output.rglob("*") if path.is_file()
    } == {
        "agent/config.yaml", "agent/AGENTS.md", "source-bundle.tar.gz", "receipt.json",
    }
    receipt = json.loads((output / "receipt.json").read_text())
    assert receipt["agent_spec_revision"].startswith("omnigent-agent-spec/1:")
    assert receipt["agent_policy_revision"].startswith("oc-tool-policy/1:")
    assert receipt["runner_attestation"]["provider_agent_version"] == 0
    assert (output / "receipt.json").stat().st_mode & 0o777 == 0o600
    assert (output / "agent" / "config.yaml").stat().st_mode & 0o777 == 0o644
    assert output.stat().st_mode & 0o777 == 0o700

    original_instructions = (output / "agent" / "AGENTS.md").read_bytes()
    (output / "agent" / "AGENTS.md").write_bytes(original_instructions + b"tampered\n")
    try:
        module.verify_materialized(output.resolve())
    except ValueError as error:
        assert "deterministic OC receipt" in str(error)
    else:
        raise AssertionError("modified Agent instructions must fail deployment verification")
    (output / "agent" / "AGENTS.md").write_bytes(original_instructions)
    assert module.verify_materialized(output.resolve()) == "verified"

    receipt_path = output / "receipt.json"
    receipt_path.chmod(0o644)
    try:
        module.verify_materialized(output.resolve())
    except ValueError as error:
        assert "mode 600" in str(error)
    else:
        raise AssertionError("public AgentSpec receipt must fail deployment verification")
    receipt_path.chmod(0o600)

    source.write_text(yaml.safe_dump(request(shell=False), sort_keys=False), encoding="utf-8")
    try:
        module.materialize(source.resolve(), (root / "no-shell").resolve())
    except ValueError as error:
        assert "cannot enforce shell=false" in str(error)
    else:
        raise AssertionError("no-shell native AgentSpec must fail closed")

    malformed = request()
    del malformed["name"]
    source.write_text(yaml.safe_dump(malformed, sort_keys=False), encoding="utf-8")
    try:
        module.materialize(source.resolve(), (root / "malformed").resolve())
    except ValueError as error:
        assert "requires string name" in str(error)
    else:
        raise AssertionError("missing required AgentSpec fields must fail as input errors")

print("Omnigent AgentSpec materializer: deterministic directory, tamper receipt and no-shell gates pass")
