from contexture import Role, Tool


class QueryInfra(Tool):
    def __init__(self):
        super().__init__(name="query", description="Query the read-only infrastructure declaration graph.", read_only=True)
    async def invoke(self, start: str | None = None, direction: str | None = None,
                     follow: list[str] | None = None, depth: int | None = None,
                     goal: str | None = None, subject: str | None = None):
        return self.channels.infra_api.query(start=start, direction=direction, follow=follow,
                                             depth=depth, goal=goal, subject=subject)


class InfraRole(Role):
    def __init__(self):
        super().__init__(
            name="infra",
            description="Read typed infrastructure declarations, graph relationships, and procedure gaps.",
            instructions="Infra YAML remains as-code truth; this capability has no runtime write path.",
            tools=[QueryInfra()],
        )


__all__ = ["InfraRole"]
