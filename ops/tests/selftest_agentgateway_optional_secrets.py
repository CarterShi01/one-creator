#!/usr/bin/env python3
"""Keep optional backend credentials isolated at agentgateway startup."""

from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
GATEWAY = ROOT / "substrate" / "tool_access" / "gateway"
SENTINEL = "oc-unconfigured-no-credential"


def main() -> int:
    targets = yaml.safe_load((GATEWAY / "targets.yaml").read_text(encoding="utf-8"))[
        "targets"
    ]
    compose = yaml.safe_load(
        (GATEWAY / "docker-compose.agentgateway.yml").read_text(encoding="utf-8")
    )
    environment = compose["services"]["agentgateway"]["environment"]

    credential_refs = set()
    for target in targets.values():
        value = (
            target.get("policies", {})
            .get("backendAuth", {})
            .get("key", {})
            .get("value")
        )
        if isinstance(value, str) and value.startswith("$"):
            credential_refs.add(value.removeprefix("$"))

    assert credential_refs, "fixture must contain credentialed gateway backends"
    assert environment["OC_GATEWAY_TOKEN"].startswith("${OC_GATEWAY_TOKEN:?")
    for name in credential_refs:
        assert environment[name] == f"${{{name}:-{SENTINEL}}}", (
            f"{name} may expand to an empty backendAuth key and crash the shared gateway"
        )

    print(
        "agentgateway optional backend credentials: PASS "
        f"({len(credential_refs)} isolated bindings)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
