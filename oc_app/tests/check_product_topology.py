"""Product topology is independent; historical local provider contracts remain."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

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
    # OC App starts on its own: no Agent runtime or automation engine precedes it.
    assert "depends_on" not in services["oc-app"]
    # The Team external-tool gateway was retired: OC App gets no gateway address or token.
    assert not any("OC_GATEWAY" in item for item in owner["oc-app"]["environment"])
    assert "OC_RESIDENT_REPORTED_PROVIDERS_JSON=${OC_RESIDENT_REPORTED_PROVIDERS_JSON:-[]}" in owner["oc-app"]["environment"]
    assert not (ROOT / "substrate/tool_access").exists()

    selection = yaml.safe_load((ROOT / "ops/environments/core.yaml").read_text())
    deployment = selection["deployment"]
    assert set(deployment["core_project"]["source_ids"]) == {"contexture"}
    assert "hermes" not in json.dumps(deployment["required_projects"]).lower()
    assert deployment["post_apply"] == ["host-cron"]

    profiles = ROOT / "oc_app/capabilities/team/profiles"
    assert not (profiles / "oc_cockpit.py").exists()
    assert not (profiles / "oc-cockpit.md").exists()
    roster = (profiles / "__init__.py").read_text(encoding="utf-8")
    assert "OcCockpit" not in roster and ".oc_cockpit" not in roster


def main() -> int:
    check()
    print("Separated product topology and historical local provider compatibility contracts pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
