#!/usr/bin/env python3
"""Materialize one reviewed OC policy into an operator-owned Agent directory."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from oc_app.modules.runtime_session.adapters.agent_spec import (  # noqa: E402
    AgentSpecRequest, compile_agent_spec,
)
from oc_app.modules.workitem.domain.execution_policy import (  # noqa: E402
    ToolPolicy,
)


SCHEMA = "oc.omnigent-agent-spec-request/1"
ALLOWED = {
    "schema", "name", "role_ref", "harness", "sandbox_type", "project_ref",
    "workitem_ref", "card_ref", "conversation_ref", "model", "reasoning_effort",
    "tool_policy",
}


def _load(path: Path) -> dict:
    if not path.is_absolute() or not path.is_file() or path.is_symlink():
        raise ValueError("--request must be an absolute regular YAML file")
    raw = path.read_bytes()
    if len(raw) > 262_144:
        raise ValueError("AgentSpec request exceeds 256 KiB")
    value = yaml.safe_load(raw) or {}
    if not isinstance(value, dict) or value.get("schema") != SCHEMA:
        raise ValueError(f"AgentSpec request schema must be {SCHEMA}")
    unknown = set(value) - ALLOWED
    if unknown:
        raise ValueError("AgentSpec request has unknown keys: " + ",".join(sorted(unknown)))
    return value


def _compile(value: dict):
    for key in ("name", "role_ref", "harness", "sandbox_type", "project_ref"):
        if not isinstance(value.get(key), str) or not value[key].strip():
            raise ValueError(f"AgentSpec request requires string {key}")
    for key in ("workitem_ref", "card_ref", "conversation_ref", "model", "reasoning_effort"):
        if value.get(key) is not None and not isinstance(value.get(key), str):
            raise ValueError(f"AgentSpec request {key} must be a string or null")
    raw_policy = value.get("tool_policy")
    if not isinstance(raw_policy, dict):
        raise ValueError("AgentSpec request requires tool_policy")
    policy = ToolPolicy.model_validate(raw_policy)
    request = AgentSpecRequest(
        name=value.get("name"), role_ref=value.get("role_ref"),
        harness=value.get("harness"), tool_policy=policy,
        sandbox_type=value.get("sandbox_type"), project_ref=value.get("project_ref"),
        workitem_ref=value.get("workitem_ref"), card_ref=value.get("card_ref"),
        conversation_ref=value.get("conversation_ref"), model=value.get("model"),
        reasoning_effort=value.get("reasoning_effort"),
    )
    return request, policy, compile_agent_spec(request)


def _expected(request: AgentSpecRequest, policy: ToolPolicy, compiled) -> dict[str, bytes]:
    receipt = {
        "schema": "oc.omnigent-agent-spec-receipt/1",
        "name": request.name,
        "role_ref": request.role_ref,
        "harness": request.harness,
        "sandbox_type": request.sandbox_type,
        "project_ref": request.project_ref,
        "agent_spec_revision": compiled.revision,
        # This is the OC compiler tarball. The official `server --agent`
        # materializer may package identical semantic files into different tar
        # bytes; Runner records that live digest separately after registration.
        "source_bundle_sha256": compiled.bundle_sha256,
        "agent_policy_revision": compiled.policy_revision,
        "agent_policy": policy.model_dump(mode="json"),
        "runner_attestation": {
            "provider_agent_ref": "FILL_FROM_LIVE_INVENTORY",
            "provider_agent_version": 0,
            "agent_spec_revision": compiled.revision,
            "agent_bundle_sha256": "FILL_FROM_SESSION_BOUND_CONTENTS",
            "agent_policy_revision": compiled.policy_revision,
            "agent_policy": policy.model_dump(mode="json"),
        },
    }
    return {
        "agent/config.yaml": compiled.config_yaml.encode(),
        "agent/AGENTS.md": compiled.instructions.encode(),
        "source-bundle.tar.gz": compiled.bundle,
        "receipt.json": (json.dumps(
            receipt, ensure_ascii=False, indent=2, sort_keys=True,
        ) + "\n").encode(),
    }


def _materialized_files(output: Path) -> dict[str, bytes]:
    if not output.is_absolute() or not output.is_dir() or output.is_symlink():
        raise ValueError("--out must be an absolute regular materializer directory")
    if output.stat().st_mode & 0o077:
        raise ValueError("materialized AgentSpec directory must not be group/world accessible")
    limits = {
        "agent/config.yaml": 262_144,
        "agent/AGENTS.md": 262_144,
        "source-bundle.tar.gz": 2 * 1024 * 1024,
        "receipt.json": 262_144,
    }
    actual: dict[str, bytes] = {}
    for path in output.rglob("*"):
        if path.is_symlink():
            raise ValueError("materialized AgentSpec directory must not contain symlinks")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError("materialized AgentSpec directory contains a special file")
        name = path.relative_to(output).as_posix()
        if name not in limits:
            raise ValueError("materialized AgentSpec directory contains unexpected files")
        if path.stat().st_size > limits[name]:
            raise ValueError(f"materialized AgentSpec file is too large: {name}")
        actual[name] = path.read_bytes()
    if set(actual) != set(limits):
        raise ValueError("materialized AgentSpec directory is incomplete")
    if (output / "receipt.json").stat().st_mode & 0o077:
        raise ValueError("materialized AgentSpec receipt must be mode 600")
    return actual


def verify_materialized(output: Path) -> str:
    """Recompile mounted semantic files and require byte-identical OC output."""
    actual = _materialized_files(output)
    try:
        receipt = json.loads(actual["receipt.json"])
        config = yaml.safe_load(actual["agent/config.yaml"])
    except (UnicodeError, json.JSONDecodeError, yaml.YAMLError) as error:
        raise ValueError("materialized AgentSpec metadata is invalid") from error
    if not isinstance(receipt, dict) or receipt.get("schema") != "oc.omnigent-agent-spec-receipt/1":
        raise ValueError("materialized AgentSpec receipt schema is invalid")
    if not isinstance(config, dict):
        raise ValueError("materialized AgentSpec config is invalid")
    params = config.get("params")
    executor = config.get("executor")
    executor_config = executor.get("config") if isinstance(executor, dict) else None
    os_env = config.get("os_env")
    sandbox = os_env.get("sandbox") if isinstance(os_env, dict) else None
    if not all(isinstance(value, dict) for value in (params, executor, executor_config, sandbox)):
        raise ValueError("materialized AgentSpec config shape is invalid")
    try:
        policy = ToolPolicy.model_validate(receipt.get("agent_policy"))
        request = AgentSpecRequest(
            name=config.get("name"), role_ref=params.get("oc_role_ref"),
            harness=executor_config.get("harness"), tool_policy=policy,
            sandbox_type=sandbox.get("type"), project_ref=params.get("oc_project_ref"),
            workitem_ref=params.get("oc_workitem_ref"), card_ref=params.get("oc_card_ref"),
            conversation_ref=params.get("oc_conversation_ref"), model=executor.get("model"),
            reasoning_effort=executor.get("reasoning_effort"),
        )
        compiled = compile_agent_spec(request)
    except (TypeError, ValueError) as error:
        raise ValueError("materialized AgentSpec cannot be recompiled") from error
    if actual != _expected(request, policy, compiled):
        raise ValueError("materialized AgentSpec differs from its deterministic OC receipt")
    return "verified"


def materialize(request_path: Path, output: Path) -> str:
    if not output.is_absolute() or output in {Path("/"), Path("/home"), Path("/root")}:
        raise ValueError("--out must be a narrow absolute directory")
    value = _load(request_path)
    request, policy, compiled = _compile(value)
    files = _expected(request, policy, compiled)
    if output.exists():
        if not output.is_dir() or output.is_symlink():
            raise ValueError("existing --out must be a regular directory")
        actual = {}
        for path in output.rglob("*"):
            if path.is_symlink():
                raise ValueError("existing AgentSpec directory must not contain symlinks")
            if path.is_file():
                actual[path.relative_to(output).as_posix()] = path.read_bytes()
            elif not path.is_dir():
                raise ValueError("existing AgentSpec directory contains a special file")
        if actual != files:
            raise ValueError("existing AgentSpec directory differs; use a new revision directory")
        return "noop"

    output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = Path(tempfile.mkdtemp(prefix=".agent-spec-", dir=output.parent))
    try:
        for name, body in files.items():
            target = temporary / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
            target.chmod(0o600 if name == "receipt.json" else 0o644)
        temporary.chmod(0o700)
        os.replace(temporary, output)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
    return "materialized"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--request")
    parser.add_argument("--out", required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    try:
        if args.verify:
            if args.request:
                raise ValueError("--verify cannot be combined with --request")
            state = verify_materialized(Path(args.out))
        else:
            if not args.request:
                raise ValueError("--request is required unless --verify is used")
            state = materialize(Path(args.request), Path(args.out))
    except (OSError, TypeError, ValueError, yaml.YAMLError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    print(state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
