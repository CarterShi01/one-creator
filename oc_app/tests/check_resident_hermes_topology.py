"""Conversation and Cron Hermes keep their runtime responsibilities separate."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from hermes.provider_contract import information_provider_contract, provider_contract


ROOT = Path(__file__).resolve().parents[2]


def check() -> None:
    compose = (ROOT / "ops/compose/stack.yml").read_text(encoding="utf-8")
    services = yaml.safe_load(compose)["services"]
    assert "hermes-cockpit" not in services

    resident = json.dumps(services["hermes-agent"], ensure_ascii=False)
    assert "OC_TOKEN=${OC_COCKPIT_TOKEN:-}" in resident
    assert "API_SERVER_ENABLED=true" in resident
    assert "HERMES_GATEWAY_BOOTSTRAP_STATE=running" in resident
    assert services["hermes-agent"]["command"] == ["sleep", "infinity"]
    assert "HANDS_WORKSPACE" in resident and ":/workspace:ro" not in resident
    assert "http://127.0.0.1:8643/health" in resident
    assert "hermes-agent-src-v021:/opt/hermes" in resident

    oc_app = json.dumps(services["oc-app"], ensure_ascii=False)
    assert "OC_HERMES_GATEWAY_URL" not in oc_app
    assert "OC_HERMES_GATEWAY_KEY" not in oc_app
    assert "OC_HERMES_ASSISTANT_URL=http://hermes-agent:8643" in oc_app
    assert "OC_HERMES_ASSISTANT_KEY=${API_SERVER_KEY:-}" in oc_app
    assert services["hermes-agent"]["depends_on"]["oc-app"]["condition"] == "service_healthy"
    assert "hermes-agent" not in services["oc-app"].get("depends_on", {})
    assert services["oc-app"]["environment"].count("OC_HERMES_SCHEDULE_URL=http://cron-hermes:8645") == 1
    assert "hermes-schedule" not in services
    assert services["cron-hermes"]["depends_on"]["oc-app"]["condition"] == "service_healthy"

    contract = provider_contract()
    assert contract["responsibilities"] == ["cockpit-assistant-session"]
    assert contract["business_write_via"] == "oc-app"
    assert "business-orchestrator" in contract["forbidden_authorities"]
    information = information_provider_contract()
    assert information["responsibilities"] == ["information-processing"]
    assert information["fixed_role"] == "info-interaction-officer"
    assert information["external_delivery_via"] == "information-outbox"

    profiles = ROOT / "oc_app/capabilities/team/profiles"
    assert not (profiles / "oc_cockpit.py").exists()
    assert not (profiles / "oc-cockpit.md").exists()
    roster = (profiles / "__init__.py").read_text(encoding="utf-8")
    assert "OcCockpit" not in roster and ".oc_cockpit" not in roster

    release = (ROOT / "tools/release-cockpit.sh").read_text(encoding="utf-8")
    assert "wait_container_healthy oc-hermes-agent" in release
    assert "oc-hermes-cockpit" in release  # explicit one-time retirement
    assert "oc-runner-hermes" not in release
    assert "omnigent-server" in release and "oc-work-automation" in release
    assert "source_manager.py path --id contexture" in release
    assert 'export PYTHONPATH="$CONTEXTURE_SRC${PYTHONPATH:+:$PYTHONPATH}"' in release


def main() -> int:
    check()
    print("Hermes topology: Conversation owns chat; Information owns external processing; Cron owns schedules")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
