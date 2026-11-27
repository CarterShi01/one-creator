"""Authenticated read-only adapter for the Project/Team Type projection."""

from dataclasses import dataclass
from typing import Any

from oc_app.modules.project.api import ProjectTypeCatalogAPI

from .query import QueryController


@dataclass(slots=True)
class ProjectTypesHttpQuery(QueryController):
    catalog: ProjectTypeCatalogAPI

    async def try_handle(self, scope: dict, send: Any) -> bool:
        if str(scope.get("method") or "GET").upper() != "GET" or scope.get("path") != "/v1/projects/types":
            return False
        await self.invoke(scope, send, self.catalog.list_catalog)
        return True


__all__ = ["ProjectTypesHttpQuery"]
