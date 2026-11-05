"""Product topology is independent; historical local provider contracts remain."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from hermes.provider_contract import information_provider_contract, provider_contract


ROOT = Path(__file__).resolve().parents[2]


def check() -> None:
    from ops.generate_runtime import compile_environment

    compiled = compile_environment("core")
    expected = next(value for path, value in compiled.items() if path.endswith("stack.yml"))
    compose = (ROOT / "ops/compose/stack.yml").read_text(encoding="utf-8")
    assert compose == expected, "product stack must match current owner fragments"
    services = yaml.safe_load(compose)["services"]
    assert not any("hermes" in name for name in services)
    owner = yaml.safe_load((ROOT / "oc_app/runtime/compose.yaml").read_text())["services"]
    assert services["oc-app"] == owner["oc-app"]
    assert "hermes" not in json.dumps(owner).lower()
    assert set(services["oc-app"]["depends_on"]) == {
        "omnigent-server", "oc-prefect", "oc-kanboard",
    }
    assert "OC_GATEWAY_URL=http://oc-agentgateway:3000" in owner["oc-app"]["environment"]
    assert "OC_RESIDENT_REPORTED_PROVIDERS_JSON=${OC_RESIDENT_REPORTED_PROVIDERS_JSON:-[]}" in owner["oc-app"]["environment"]
    gateway = yaml.safe_load((ROOT / "substrate/tool_access/gateway/docker-compose.agentgateway.yml").read_text())
    product_gateway = gateway["services"]["agentgateway"]
    assert "hermes" not in json.dumps(product_gateway).lower()
    assert gateway["networks"]["oc-runtime-net"]["external"] is True
    assert gateway["networks"]["oc-runtime-net"]["name"] == yaml.safe_load(compose)["networks"]["oc-runtime-net"]["name"]

    selection = yaml.safe_load((ROOT / "ops/environments/core.yaml").read_text())
    deployment = selection["deployment"]
    assert set(deployment["core_project"]["source_ids"]) == {"omnigent", "contexture"}
    assert "hermes" not in json.dumps(deployment["required_projects"]).lower()
    assert deployment["post_apply"] == ["host-cron"]

    # Compatibility metadata remains available to local/independent callers;
    # its availability must not make it an installed product dependency.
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
    for marker in ("hermes.tar.gz", "providers/hermes", "register_provisioned",
                   "hermes-agent", "cron-hermes", "oc-hermes-cockpit", "docker rm",
                   "PROVIDER_HERMES_SCOPE", "founder-bootstrap"):
        assert marker not in release, marker
    assert "omnigent-server" in release and "oc-work-automation" in release
    assert "source_manager.py path --id contexture" in release
    assert 'export PYTHONPATH="$CONTEXTURE_SRC${PYTHONPATH:+:$PYTHONPATH}"' in release


def main() -> int:
    check()
    print("Separated product topology and historical local provider compatibility contracts pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
