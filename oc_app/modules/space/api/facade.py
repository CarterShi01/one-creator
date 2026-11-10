"""Public Space contract consumed by the HTTP adapter and composition."""

from __future__ import annotations

from typing import IO, Any, Protocol


class SpaceAPI(Protocol):
    def tree(self, path: str = "") -> dict[str, Any]: ...

    def file(self, path: str) -> dict[str, Any]: ...

    def history_entries(self, path: str = "", *, limit: int = 50,
                        cursor: str | None = None) -> dict[str, Any]: ...

    def version(self, entry_id: str) -> dict[str, Any]: ...

    def restore(self, entry_id: str) -> dict[str, Any]: ...

    def export(self, *, include_history: bool = False) -> IO[bytes]: ...

    def import_preview(self, archive_base64: str) -> dict[str, Any]: ...

    def import_commit(self, import_id: str) -> dict[str, Any]: ...


__all__ = ["SpaceAPI"]
