"""Safe Project document reads, independent of Brain's project registry."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path


DEFAULT_RESOURCE_BUDGET = 256 * 1024


class ProjectDocumentNotFound(LookupError):
    """A document is missing, outside its project root, or cannot be decoded."""


class ProjectDocuments:
    """Read a document only beneath the root selected by the host.

    Root selection is intentionally injected: a materialized repository is a
    deployment concern, while path validation and content budgeting are the
    Project adapter's responsibility.
    """

    def __init__(self, project_root: Callable[[str], Path | str]) -> None:
        self._project_root = project_root

    @staticmethod
    def _path(root: Path, relative: str) -> Path:
        value = str(relative or "")
        if not value or value.startswith("/") or ".." in value.split("/") or "?" in value or "#" in value:
            raise ProjectDocumentNotFound(value)
        candidate = (root / value).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as error:
            raise ProjectDocumentNotFound(value) from error
        if not candidate.is_file():
            raise ProjectDocumentNotFound(value)
        return candidate

    def read_text(self, project: str, path: str, *, byte_budget: int = DEFAULT_RESOURCE_BUDGET) -> str:
        if type(byte_budget) is not int or byte_budget < 1:
            raise ValueError("byte_budget must be a positive integer")
        try:
            root = Path(self._project_root(str(project))).expanduser().resolve()
            body = self._path(root, path).read_text(encoding="utf-8")
        except ProjectDocumentNotFound:
            raise
        except (OSError, UnicodeError, LookupError) as error:
            raise ProjectDocumentNotFound(path) from error
        raw = body.encode("utf-8")
        return body if len(raw) <= byte_budget else raw[:byte_budget].decode("utf-8", "ignore")


__all__ = ["DEFAULT_RESOURCE_BUDGET", "ProjectDocumentNotFound", "ProjectDocuments"]
