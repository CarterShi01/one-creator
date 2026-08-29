"""Compile owner-local external runtime declarations into an Agent capability interface."""

from __future__ import annotations

from pathlib import Path

import yaml
from contexture import Role, Skill

from oc_app.capabilities.system_status import ManagedUnitStatus


ROOT = Path(__file__).resolve().parent


class ExternalRuntime(Role):
    """One stable third-party runtime boundary, not one running instance."""

    def __init__(self, category: str, declaration: dict) -> None:
        runtime_id = str(declaration["id"])
        super().__init__(
            name=runtime_id,
            description=(
                f"Own the {runtime_id} external runtime integration "
                f"({declaration['status']}; {declaration['upstream']})."
            ),
            instructions=(
                f"Deployment and health remain owner-local. Consumers: "
                f"{', '.join(map(str, declaration['consumers']))}."
            ),
            tools=[ManagedUnitStatus(f"external/{category}/{runtime_id}")],
        )


class ExternalCategory(Role):
    def __init__(self, name: str, runtimes: list[dict]) -> None:
        skills = []
        if name == "gateway":
            skills.append(Skill(
                name="onboard-http-mcp",
                description="Add one resident HTTP MCP integration through the shared gateway.",
                instructions=(
                    "1. Add an owner-local external/<category>/<runtime>/runtime.yaml declaration. "
                    "2. Declare its deployed unit with owner_ref pointing to that Runtime Role. "
                    "3. Add the gateway target and least-privilege profile routes. "
                    "4. Add a responsibility-owned status probe. "
                    "5. Validate External, Operations, and Contexture refs before deployment."
                ),
                uses=("external/gateway/agentgateway/status",),
            ))
        super().__init__(
            name=name,
            description=f"Own external {name} runtime integrations.",
            instructions="Choose one stable external runtime boundary.",
            children=[ExternalRuntime(name, runtime) for runtime in runtimes],
            skills=skills,
        )


def _declarations() -> dict[str, list[dict]]:
    catalog = yaml.safe_load((ROOT / "catalog.yaml").read_text(encoding="utf-8"))
    grouped: dict[str, list[dict]] = {}
    for relative in catalog["runtimes"]:
        path = ROOT / str(relative)
        declaration = yaml.safe_load(path.read_text(encoding="utf-8"))
        category = Path(str(relative)).parts[0]
        grouped.setdefault(category, []).append(declaration)
    return grouped


class ExternalRole(Role):
    def __init__(self) -> None:
        grouped = _declarations()
        super().__init__(
            name="external",
            description="Own the pinned third-party runtimes OC actually depends on.",
            instructions="Navigate by runtime category and inspect owner-local deployment declarations for physical detail.",
            uses=("infra",),
            children=[
                ExternalCategory(category, grouped[category])
                for category in sorted(grouped)
            ],
        )


__all__ = ["ExternalRole"]
