"""Shared Contexture Role surface for storage-backed context."""

from __future__ import annotations

from contexture import Role, Tool

from oc_app.capabilities.access import services


class ListContext(Tool):
    def __init__(self, service: str) -> None:
        super().__init__(name="list", description="List context metadata without reading bodies.", read_only=True)
        self._service = service

    async def invoke(self, subject_ref: str, path: str = "", limit: int = 200) -> dict:
        return getattr(services(self), self._service).list_context(subject_ref, path=path, limit=limit)


class ReadContext(Tool):
    def __init__(self, service: str) -> None:
        super().__init__(name="read", description="Read one selected context text document.", read_only=True)
        self._service = service

    async def invoke(self, subject_ref: str, ref: str, byte_budget: int = 262_144) -> dict:
        return getattr(services(self), self._service).read_context(
            subject_ref, ref=ref, byte_budget=byte_budget)


class WriteContext(Tool):
    def __init__(self, service: str) -> None:
        super().__init__(name="write", description="Create or replace one context document with optional etag CAS.")
        self._service = service

    async def invoke(self, subject_ref: str, ref: str, body: str,
                     expected_etag: str | None = None) -> dict:
        return getattr(services(self), self._service).write_context(
            subject_ref, ref=ref, body=body, expected_etag=expected_etag)


class AppendContext(Tool):
    def __init__(self, service: str) -> None:
        super().__init__(name="append", description="Append one durable context entry.")
        self._service = service

    async def invoke(self, subject_ref: str, destination: str, body: str,
                     title: str | None = None, expected_etag: str | None = None) -> dict:
        return getattr(services(self), self._service).append_context(
            subject_ref, destination=destination, body=body, title=title,
            expected_etag=expected_etag)


class ContextRole(Role):
    """Base Role; derived Roles supply domain-specific purpose and policy."""

    def __init__(self, *, service: str, description: str, instructions: str) -> None:
        super().__init__(name="context", description=description, instructions=instructions,
                         tools=[ListContext(service), ReadContext(service),
                                WriteContext(service), AppendContext(service)])


__all__ = ["AppendContext", "ContextRole", "ListContext", "ReadContext", "WriteContext"]
