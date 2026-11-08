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
            "/v1/team/roster": self.api.list_roster,
            "/v1/team/resources": lambda: self.api.list_resources(values.get("kind", "")),
        }.get(path)
        if call is None:
            return False
        await self.invoke(scope, send, call)
        return True

    # /v1/team/tree is served only from the managed generation
    # (ManagedHttpApiApplication); there is no static Team tree source.


__all__ = ["TeamHttpQuery"]
