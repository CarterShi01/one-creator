"""Looking up what an upstream library actually does today."""
from __future__ import annotations

from contexture import Tool

from oc_app.capabilities.access import agent_gateway

_ROUTE = "context7"


class ResolveLibraryId(Tool):
    binding_id = _ROUTE
    wire_name = "resolve-library-id"
    def __init__(self) -> None:
        super().__init__(
            name="resolve-library-id",
            description="把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。",
            read_only=True,
        )

    async def invoke(self, library: str) -> dict:
        """library: 库名，如 'pydantic' 或 'next.js'。"""
        return await agent_gateway(self).call(
            _ROUTE, "resolve-library-id", {"libraryName": library, "query": library},
            read_only=True,
        )


class LookUpLibraryDocs(Tool):
    binding_id = _ROUTE
    wire_name = "query-docs"
    def __init__(self) -> None:
        super().__init__(
            name="look-up-library-docs",
            description="取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。",
            read_only=True,
        )

    async def invoke(self, library_id: str, topic: str = "") -> dict:
        """library_id: resolve-library-id 的返回值；topic: 只想看的那一块，如 'streaming'。"""
        return await agent_gateway(self).call(
            _ROUTE, "query-docs",
            {"libraryId": library_id, "query": topic or "usage and API reference"},
            read_only=True,
        )


__all__ = ["LookUpLibraryDocs", "ResolveLibraryId"]
