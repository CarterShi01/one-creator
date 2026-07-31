"""MCP binding for scoped dynamic Memory/runlog/Artifact body reads."""
from __future__ import annotations

from typing import List, Optional

import context_reader


def register(mcp, *, io, principal, role, reader=None):
    reader_instance = reader

    def resolve_reader():
        nonlocal reader_instance
        if reader_instance is None:
            reader_instance = context_reader.ContextReader(principal, role)
        return reader_instance

    @mcp.tool()
    async def context_read(refs: List[str], audience: str,
                           allowed_project_refs: Optional[List[str]] = None,
                           byte_budget: int = 12000) -> dict:
        """Read authorized Memory/runlog/repo/WorkItem Artifact bodies by semantic refs.
        Cockpit-only:audience/project refs are delegated by the authenticated Panel.
        No file paths or arbitrary URLs are accepted. Brain intersects Partner access with
        public project declarations and object authority; absent and unauthorized refs both return not_found."""
        try:
            return await io(resolve_reader().read, refs, audience=audience,
                            allowed_project_refs=allowed_project_refs,
                            byte_budget=byte_budget)
        except context_reader.ContextReadError as error:
            return {"ok": False, "error": "bad_request", "detail": str(error)}
