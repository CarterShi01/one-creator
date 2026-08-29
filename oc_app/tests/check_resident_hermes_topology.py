"""Cockpit Action must remain an ingress to the one full resident Hermes."""

from __future__ import annotations

import asyncio
import runpy
from pathlib import Path

from hermes.capability_interface import ProviderContract


ROOT = Path(__file__).resolve().parents[2]


def _between(text: str, start: str, end: str) -> str:
    before, marker, tail = text.partition(start)
    assert marker, f"missing section: {start}"
    section, marker, _after = tail.partition(end)
    assert marker, f"missing section terminator: {end}"
    return section


def check() -> None:
    compose = (ROOT / "ops/compose/stack.yml").read_text(encoding="utf-8")
    assert "\n  hermes-cockpit:" not in compose
    assert "OC_HERMES_GATEWAY_URL=http://hermes-agent:8643" in compose

    resident = _between(compose, "\n  hermes-agent:\n", "\n  # ── 自动化 Runner")
    assert "OC_TOKEN=${OC_COCKPIT_TOKEN:-}" in resident
    assert "API_SERVER_ENABLED=true" in resident
    assert "HANDS_WORKSPACE" in resident and ":/workspace:ro" not in resident
    assert "http://127.0.0.1:8643/health" in resident

    oc_app = _between(compose, "\n  oc-app:\n", "\n  # ── 可视化看板")
    assert "OC_HERMES_GATEWAY_URL=http://hermes-agent:8643" in oc_app
    assert "OC_HERMES_WORKSPACE_ROOT=/workspace" in oc_app
    assert "hermes-agent:\n        condition: service_healthy" in oc_app

    contract = asyncio.run(ProviderContract().invoke())
    for responsibility in (
        "external-interaction", "scheduled-trigger", "resident-agent-runs"
    ):
        assert responsibility in contract["responsibilities"]
    assert contract["business_write_via"] == "oc-app"
    assert "business-orchestrator" in contract["forbidden_authorities"]

    namespace = runpy.run_path(str(ROOT / "vendor/hermes-agent/toolsets.py"))
    tools = set(namespace["resolve_toolset"]("hermes-api-server"))
    required = {
        "terminal", "read_file", "write_file", "patch", "search_files",
        "delegate_task", "cronjob",
    }
    assert required <= tools, f"resident API tool plane narrowed: {sorted(required - tools)}"

    profiles = ROOT / "oc_app/capabilities/team/profiles"
    assert not (profiles / "oc_cockpit.py").exists()
    assert not (profiles / "oc-cockpit.md").exists()
    roster = (profiles / "__init__.py").read_text(encoding="utf-8")
    assert "OcCockpit" not in roster and ".oc_cockpit" not in roster

    ui = (ROOT / "cockpit/web/src/components/AgentChat.tsx").read_text(encoding="utf-8")
    assert "固定后端：常驻 Hermes · 完整工具面 · /workspace" in ui

    release = (ROOT / "tools/release-cockpit.sh").read_text(encoding="utf-8")
    assert "wait_container_healthy oc-hermes-agent" in release
    assert "oc-hermes-cockpit" in release  # explicit one-time retirement

    metadata_patch = (
        ROOT / "hermes/patches/agent/0002-api-server-run-metadata.patch"
    ).read_text(encoding="utf-8")
    assert "metadata=run_metadata" in metadata_patch
    assert "'metadata' exceeds 16 KiB" in metadata_patch


def main() -> int:
    check()
    print("resident Hermes: single ingress, full tool plane, workspace, and 3-role contract pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
