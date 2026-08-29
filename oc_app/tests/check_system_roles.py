"""System responsibilities reuse the one OC disclosure and Tool runtime."""

from __future__ import annotations

import asyncio

from contexture.server import compile_application

from oc_app.bootstrap.application import app


async def check() -> None:
    compiled = compile_application(app)
    server = compiled.server()
    api = server.surface.api

    roots = {card["ref"] for card in compiled.disclosure.skeleton()["roles"]}
    assert {
        "architecture", "infra", "hermes", "distribution", "external",
        "storage", "runner", "cockpit", "operations",
    } <= roots
    assert not hasattr(compiled, "operations")

    telemetry_role = await api.open("operations/telemetry")
    assert telemetry_role["ref"] == "operations/telemetry"
    assert {card["ref"] for card in telemetry_role["tools"]} == {
        "operations/telemetry/node-usage", "operations/telemetry/collector-status",
    }
    assert "observation" not in telemetry_role
    assert compiled.telemetry.usage("operations/telemetry").call_count == 1

    usage = await api.invoke_read_only(
        "operations/telemetry/node-usage",
        {"ref": "operations/telemetry"},
    )
    assert usage["call_count"] == 1
    assert usage["error_count"] == 0

    infra = await api.open("infra")
    assert {card["ref"] for card in infra["roles"]} == {
        "infra/machines", "infra/host-substrate", "infra/connectivity", "infra/assurance",
    }
    validation = await api.invoke_read_only("infra/assurance/validate")
    assert isinstance(validation.get("ok"), bool)

    registry = await api.invoke_read_only("operations/deployment/validate-registry")
    assert registry["ok"], registry["errors"]

    connector = await api.open("external/connectors/langbot")
    assert connector["ref"] == "external/connectors/langbot"
    assert "observation" not in connector


def main() -> int:
    asyncio.run(check())
    print("oc_app system Roles: one disclosure, state Tools, and runtime telemetry pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
