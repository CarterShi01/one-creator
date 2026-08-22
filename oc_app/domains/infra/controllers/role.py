from contexture import Role, Tool

from ..use_cases import query_infra


class QueryInfra(Tool):
    def __init__(self) -> None: super().__init__(name="query", description="Query the read-only infrastructure declaration graph.", read_only=True)
    async def invoke(self, start: str | None = None, direction: str | None = None, follow: list[str] | None = None,
                     depth: int | None = None, goal: str | None = None, subject: str | None = None) -> dict:
        return query_infra(self.channels.infra_repository, start=start, direction=direction, follow=follow, depth=depth, goal=goal, subject=subject)


class InfraRole(Role):
    def __init__(self) -> None:
        super().__init__(name="infra", description="Read infrastructure declarations, graph relationships, and procedure gaps.",
                         instructions="Infra YAML remains as-code truth. This Role has no write path.", tools=[QueryInfra()])
