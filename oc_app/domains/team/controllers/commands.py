"""Host-bound Team declaration write controllers."""

from contexture import Tool

from ..use_cases import upsert_resource, upsert_role


class UpsertTeamRole(Tool):
    def __init__(self) -> None:
        super().__init__(name="upsert-role", description="Create or update one Team routing role declaration.")

    async def invoke(self, name: str, labels: dict | None = None, model: str | None = None,
                     description: str | None = None, bind: list | None = None,
                     metadata: dict | None = None) -> dict:
        return upsert_role(self.channels.team_declaration_repository, name, labels=labels,
                           model=model, description=description, bind=bind, metadata=metadata)


class UpsertTeamResource(Tool):
    def __init__(self) -> None:
        super().__init__(name="upsert-resource", description="Create or update one Team capability-catalog resource declaration.")

    async def invoke(self, name: str, labels: dict | None = None, description: str | None = None,
                     license: str | None = None, mcp: dict | None = None,
                     metadata: dict | None = None) -> dict:
        return upsert_resource(self.channels.team_declaration_repository, name, labels=labels,
                               description=description, license=license, mcp=mcp, metadata=metadata)
