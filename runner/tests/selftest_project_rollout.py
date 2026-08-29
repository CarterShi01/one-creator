#!/usr/bin/env python3
"""M8 canary routing keeps non-selected Projects on the rollback lane."""

from __future__ import annotations

import os
import hashlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import yaml

from runner.oc_runner import cli
from runner.oc_runner.models import DriverHealth


def _config(path: Path, *, base_driver: str = "codex-acp") -> None:
    agent_policy = {
        "version": 1, "filesystem": "workspace-write", "shell": True,
        "network": False,
        "derived_from": {
            "autonomy": "mode-a", "risk": "low",
            "intent": "build", "kind": "engineering",
        },
    }
    policy_revision = "oc-tool-policy/1:" + hashlib.sha256(json.dumps(
        agent_policy, sort_keys=True, separators=(",", ":"),
    ).encode()).hexdigest()
    path.write_text(yaml.safe_dump({
        "version": 5,
        "runner_id": "runner-canary",
        "hand_ref": "hand://codex-core",
        "driver": base_driver,
        "projects": {
            "stable": {"workdir": "/work/stable"},
            "canary": {
                "workdir": "/work/canary-local",
                "runtime_workspace": "/work/canary-runtime",
            },
        },
        "runtime": {
            "enabled": False,
            "server_url": "https://runtime.example.test",
            "auth_file": "/private/auth.json",
            "provider_agent_ref": "agent_codex",
            "provider_agent_version": 3,
            "agent_spec_revision": "omnigent-agent-spec/1:" + "a" * 64,
            "agent_bundle_sha256": "b" * 64,
            "agent_policy_revision": policy_revision,
            "agent_policy": agent_policy,
            "provider_host_ref": "host_core",
            "provider_harness": "codex-native",
            "projects": [],
            "session_provider": "inherit",
        },
    }, sort_keys=False), encoding="utf-8")


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-runner-project-rollout-") as directory:
        path = Path(directory) / "runner.yaml"
        _config(path)
        with patch.dict(os.environ, {
            "OC_RUNNER_SESSION_PROVIDER": "omnigent",
            "OC_RUNNER_OMNIGENT_PROJECTS": "canary",
        }, clear=False):
            cfg = cli.load_config(str(path))
        assert cfg["driver"] == "codex-acp", "rollout mutated the rollback lane"
        assert cli.project_drivers(cfg) == {
            "stable": "codex-acp", "canary": "codex-omnigent",
        }
        assert "runtime_host_ref" not in cli._next_work_args(cfg, "stable")
        assert cli._next_work_args(cfg, "canary")["runtime_host_ref"] == "host_core"
        assert cli.runtime_workdir_for(cfg, "canary") == "/work/canary-runtime"
        selected = cli.DRIVER_REGISTRY.get("codex-omnigent")
        with patch.object(selected, "health", return_value=DriverHealth(True)):
            receipt = cli.omnigent_canary_preflight(cfg)
        assert receipt["ready"] is True
        assert receipt["projects"] == [{
            "project": "canary", "driver": "codex-omnigent",
            "ready": True, "reason": "",
        }]
        encoded = __import__("json").dumps(receipt)
        assert "/work/" not in encoded and "auth.json" not in encoded
        assert '"filesystem"' not in encoded and "token" not in encoded
        assert receipt["rollback"] == {"session_provider": "acp-gateway"}
        receipt_path = Path(directory) / "receipts" / "canary.json"
        cli._write_private_json(str(receipt_path), receipt)
        assert receipt_path.stat().st_mode & 0o777 == 0o600
        assert __import__("json").loads(receipt_path.read_text())["ready"] is True

        # Install/repair narrows an existing config to the same private mode as
        # atomic configure; it refuses link tricks instead of chmod-following.
        path.chmod(0o664)
        with patch.object(cli, "CONFIG_PATH", str(path)):
            cli._write_default_config_if_missing()
        assert path.stat().st_mode & 0o777 == 0o600
        linked = path.with_name("linked-runner.yaml")
        linked.symlink_to(path)
        with patch.object(cli, "CONFIG_PATH", str(linked)):
            try:
                cli._write_default_config_if_missing()
            except SystemExit as error:
                assert "regular file" in str(error)
            else:
                raise AssertionError("Runner install followed a config symlink")

        ghost = __import__("copy").deepcopy(cfg)
        ghost["runtime"]["projects"].append("not-configured")
        with patch.object(selected, "health", return_value=DriverHealth(True)):
            blocked = cli.omnigent_canary_preflight(ghost)
        assert blocked["ready"] is False
        assert "runner.runtime.unknown_projects:not-configured" in blocked["reasons"]

        malformed = __import__("copy").deepcopy(cfg)
        malformed["runtime"]["agent_mode"] = "registered-agent"
        malformed["runtime"]["agent_policy"] = {"not_json": {1, 2}}
        with patch.object(selected, "health", return_value=DriverHealth(False, "bad policy")):
            malformed_receipt = cli.omnigent_canary_preflight(malformed)
        assert malformed_receipt["ready"] is False
        assert "runner.runtime.agent_policy_not_json" in malformed_receipt["reasons"]

        # An empty canary list is a no-op, never an accidental all-project cutover.
        with patch.dict(os.environ, {
            "OC_RUNNER_SESSION_PROVIDER": "omnigent",
            "OC_RUNNER_OMNIGENT_PROJECTS": "",
        }, clear=False):
            none = cli.load_config(str(path))
        assert set(cli.project_drivers(none).values()) == {"codex-acp"}

        # The explicit rollback switch wins even if the persisted base lane is
        # already Omnigent, so an operator can recover without editing YAML.
        _config(path, base_driver="codex-omnigent")
        with patch.dict(os.environ, {
            "OC_RUNNER_SESSION_PROVIDER": "acp-gateway",
        }, clear=False):
            rolled_back = cli.load_config(str(path))
        assert set(cli.project_drivers(rolled_back).values()) == {"codex-acp"}
        assert rolled_back["runtime"]["enabled"] is False

        try:
            cli.load_config(str(path.with_name("missing.yaml")))
        except Exception as error:  # pragma: no cover - default config is valid
            raise AssertionError("default Runner config became invalid") from error

    print("Runner M8 project canary: mixed lane, empty allow-list and rollback pass")


if __name__ == "__main__":
    check()
