"""Project Type resolution against the current Team Role authority."""

from __future__ import annotations

from contexture import Role, Tool

from oc_app.capabilities.access import services


class ResolveProjectTypes(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="resolve",
            read_only=True,
            description=(
                "Resolve one existing Project's types, or a proposed types list, "
                "to mandatory Team Role refs without running them."
            ),
        )

    async def invoke(
        self, project: str = "", types: list[str] | None = None,
    ) -> dict:
        slug = str(project or "").strip()
        if bool(slug) == (types is not None):
            raise ValueError("provide exactly one of project or types")
        if slug:
            row = services(self).project_api.get_project(slug)
            result = services(self).team_api.resolve_project_types(
                list(row.get("types") or [])
            )
            return {"project": slug, "revision": row.get("revision"), **result}
        return services(self).team_api.resolve_project_types(list(types or []))


class ProjectTypesRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="types",
            description="Resolve mandatory Project Types to Team Roles before typed work.",
            instructions=(
                "Project Type is a mandatory behavior contract, unlike an inert Tag. "
                "Resolve the complete types list first. If any Type is unresolved, do not "
                "perform semantic writes or judgements. Open every returned Role ref and its "
                "relevant Skill before using Project owner Tools. Resolution itself never "
                "runs Skills or creates side effects."
            ),
            tools=[ResolveProjectTypes()],
        )


__all__ = ["ProjectTypesRole", "ResolveProjectTypes"]
