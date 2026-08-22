"""Authorized Work Unit body reads through injected storage resolution."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path


DEFAULT_RESOURCE_BUDGET = 256 * 1024


class WorkUnitNotFound(LookupError):
    pass


class WorkUnitResources:
    def __init__(self, *, authorize: Callable[[str], object], resolve: Callable[[str], str | Path | None]) -> None:
        self._authorize, self._resolve = authorize, resolve

    @staticmethod
    def _uri(project: str, path: str) -> str:
        project, path = str(project or ""), str(path or "").strip("/")
        if not project or not path or ".." in path.split("/") or "?" in path or "#" in path:
            raise WorkUnitNotFound(path)
        return f"work://{project}/{path}"

    def read(self, project: str, path: str, *, byte_budget: int = DEFAULT_RESOURCE_BUDGET) -> str:
        if type(byte_budget) is not int or byte_budget < 1:
            raise ValueError("byte_budget must be a positive integer")
        try:
            self._authorize(project)
            uri = self._uri(project, path)
            resolved = self._resolve(uri)
            if resolved is None:
                raise WorkUnitNotFound(uri)
            target = Path(resolved)
            if target.is_dir():
                body = "\n".join(sorted(item.relative_to(target).as_posix() for item in target.rglob("*") if item.is_file()))
            elif target.is_file():
                body = target.read_text(encoding="utf-8")
            else:
                raise WorkUnitNotFound(uri)
            raw = body.encode("utf-8")
            return body if len(raw) <= byte_budget else raw[:byte_budget].decode("utf-8", "ignore")
        except WorkUnitNotFound:
            raise
        except (KeyError, LookupError, PermissionError, OSError, UnicodeError, ValueError) as error:
            raise WorkUnitNotFound(f"work://{project}/{path}") from error


__all__ = ["DEFAULT_RESOURCE_BUDGET", "WorkUnitNotFound", "WorkUnitResources"]
