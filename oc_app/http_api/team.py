from dataclasses import dataclass
from typing import Any

from oc_app.modules.team.api import TeamAPI

from .query import QueryController, query_values


@dataclass(slots=True)
class TeamHttpQuery(QueryController):
    api: TeamAPI

    async def try_handle(self, scope: dict, send: Any) -> bool:
        if str(scope.get("method") or "GET").upper() != "GET":
            return False
        path = str(scope.get("path") or "")
        values = query_values(scope)
        call = {
            "/v1/team/tree": self.static_tree_source,
            "/v1/team/roster": self.api.list_roster,
            "/v1/team/resources": lambda: self.api.list_resources(values.get("kind", "")),
        }.get(path)
        if call is None:
            return False
        await self.invoke(scope, send, call)
        return True

    def static_tree_source(self) -> dict[str, str]:
        self.api.list_roster()
        return {"schema": "oc.team-tree-source/1", "source": "static"}


__all__ = ["TeamHttpQuery"]
