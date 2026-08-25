from dataclasses import dataclass
from typing import Any

from oc_app.modules.project.api import ProjectAPI

from .query import QueryController


@dataclass(slots=True)
class ProjectHttpQuery(QueryController):
    api: ProjectAPI

    async def try_handle(self, scope: dict, send: Any) -> bool:
        if str(scope.get("method") or "GET").upper() != "GET" or scope.get("path") != "/v1/projects":
            return False
        await self.invoke(scope, send, self.api.list_projects)
        return True


__all__ = ["ProjectHttpQuery"]
