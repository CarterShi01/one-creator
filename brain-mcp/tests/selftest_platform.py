#!/usr/bin/env python3
"""Platform onboarding contract for the compiled OC agent interface.

The platform boundary is owned by Distribution.  A new Hand target is added by
declaring one target descriptor and implementing its renderer; Domain, Team and
Brain must remain platform-agnostic.  This test deliberately compiles every
target rather than looking for the retired per-Hand Team adapters.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml


REPO = Path(__file__).resolve().parents[2]
BRAIN = REPO / "brain-mcp"
DIST = REPO / "distribution"
sys.path.insert(0, str(BRAIN))
import _paths  # noqa: E402,F401
import persona as P  # noqa: E402

results: list[bool] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    results.append(bool(condition))
    print(("✅" if condition else "❌") + f" {name}" + (f" — {detail}" if detail else ""))


# Brain's application surface remains independent of the target Hand.
expected_intents = (P.WORK_INTENTS | P.LEARN_INTENTS | P.RECALL_INTENTS | P.READ_TEAM
                    | P.PLAN_INTENTS | P.TEAM_INTENTS | P.TEAM_DRAFTS
                    | P.WORKITEM_INTENTS | P.PROJECT_INTENT_INTENTS | P.DESK)
check("Brain intent surface is composed from domain sets",
      P.INTENTS == expected_intents)
check("orchestrator surface contains the hand surface",
      P.surface_for("orchestrator") == P.COCKPIT_SURFACE
      and P.HAND_SURFACE <= P.COCKPIT_SURFACE)

target_files = sorted((DIST / "targets").glob("*.yaml"))
declared: dict[str, dict] = {}
for path in target_files:
    document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    target = document.get("target")
    declared[str(target)] = document
    capabilities = document.get("capabilities") or {}
    required_capabilities = {
        "profile_discovery", "profile_body_load", "skill_body_load",
        "entrypoint_discovery", "entrypoint_body_load", "mcp_registration",
        "mcp_operation_filter", "mcp_schema_defer", "session_refresh",
        "lifecycle_bindings", "human_status", "usage_receipt",
    }
    check(f"{target}: target descriptor is complete",
          document.get("schema") == "oc.target/2"
          and bool(document.get("hand"))
          and set(capabilities) == required_capabilities
          and all(value in {"native", "emulated", "unsupported"}
                  for value in capabilities.values()))

check("exactly the supported Hand targets are declared",
      set(declared) == {"claude-code", "codex", "hermes"}, str(sorted(declared)))

with tempfile.TemporaryDirectory() as td:
    proc = subprocess.run(
        [sys.executable, str(DIST / "package" / "build_release.py"), "--out", td],
        cwd=REPO, capture_output=True, text=True)
    check("all target packages compile from AgentProfile + McpClientManifest",
          proc.returncode == 0, (proc.stdout + proc.stderr)[-500:])
    for target in sorted(declared):
        manifest_path = Path(td) / f"{target}.manifest.json"
        tar_path = Path(td) / f"{target}.tar.gz"
        manifest = json.loads(manifest_path.read_text()) if manifest_path.is_file() else {}
        check(f"{target}: deterministic package boundary exists",
              tar_path.is_file() and manifest.get("schema") == "oc.bundle/2"
              and manifest.get("target") == target
              and str(manifest.get("tar_digest", "")).startswith("sha256:"))

ok = sum(results)
print(f"\n== {ok}/{len(results)} checks passed ==")
raise SystemExit(0 if ok == len(results) else 1)
