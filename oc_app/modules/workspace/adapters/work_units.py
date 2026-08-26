"""Storage-catalog adapter for execution WorkUnit document trees."""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import yaml
from storage.api import StorageCatalog

from ..domain import WorkUnitRef, validate_project, validate_unit


class StorageWorkUnitRepository:
    def __init__(self, catalog: StorageCatalog) -> None:
        self._catalog = catalog

    def _root(self, project: str, unit: str) -> Path:
        return self._catalog.location("work.unit", project=project, unit=unit).path

    def unit_path(self, project: str, unit: str) -> Path:
        return self._root(validate_project(project), validate_unit(unit))

    def context_path(self, project: str, unit: str) -> Path:
        """Resolve active or archived bytes without changing the stable work ref."""
        active = self.unit_path(project, unit)
        archive = active.parent / "archive" / validate_unit(unit)
        if active.is_dir() and not active.is_symlink():
            return active
        if archive.is_dir() and not archive.is_symlink():
            return archive
        return active

    def create_unit(self, project: str, unit: str) -> dict:
        project, unit = validate_project(project), validate_unit(unit)
        root = self._root(project, unit)
        for path in (root, root / "context", root / "reports", root / "outputs"):
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
        return {"ref": WorkUnitRef(project, unit).uri, "path": str(root)}

    def write_document(self, ref: WorkUnitRef, body: str, *, front: dict) -> dict:
        if not isinstance(body, str):
            raise ValueError("body must be a string")
        if len(body.encode("utf-8")) > 1_048_576:
            raise ValueError("body exceeds 1048576 bytes")
        base = self._root(ref.project, ref.unit).resolve()
        target = (base / ref.path).resolve()
        try:
            target.relative_to(base)
        except ValueError as error:
            raise ValueError("workspace path escapes unit") from error
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = target.resolve()
        try:
            target.relative_to(base)
        except ValueError as error:
            raise ValueError("workspace path escapes unit") from error
        text = body if ref.path.endswith(".yaml") else self._render(front, body)
        descriptor, temporary = tempfile.mkstemp(prefix=".oc-workspace-", dir=target.parent)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(text)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        return {"ref": ref.uri, "bytes": len(text.encode("utf-8")),
                "owner": front["owner"], "tier": front["tier"]}

    def read_document(self, ref: WorkUnitRef, *, byte_budget: int) -> dict:
        if type(byte_budget) is not int or byte_budget < 0:
            raise ValueError("byte_budget must be non-negative")
        base = self._root(ref.project, ref.unit).resolve()
        if not base.is_dir() or base.is_symlink():
            raise FileNotFoundError(ref.uri)
        if not ref.path:
            entries = [path.relative_to(base).as_posix() for path in sorted(base.rglob("*"))
                       if path.is_file() and not path.is_symlink()
                       and (path.suffix == ".md" or path.name == "artifact-index.yaml")]
            return {"ref": ref.uri, "kind": "listing", "entries": entries,
                    "project_ref": f"project://{ref.project}", "unit": ref.unit}
        target = (base / ref.path).resolve()
        try:
            target.relative_to(base)
        except ValueError as error:
            raise FileNotFoundError(ref.uri) from error
        if not target.is_file() or target.is_symlink():
            raise FileNotFoundError(ref.uri)
        text = target.read_text(encoding="utf-8", errors="replace")
        encoded = text.encode("utf-8")
        truncated = len(encoded) > byte_budget
        if truncated:
            text = encoded[:byte_budget].decode("utf-8", "ignore")
        return {"ref": ref.uri, "kind": "document", "content": text,
                "truncated": truncated, "project_ref": f"project://{ref.project}",
                "unit": ref.unit, "front": self._frontmatter(target)}

    def list_units(self, project: str) -> list[str]:
        slug = validate_project(project)
        root = self._catalog.collection_path("work.unit", project=slug)
        if not root.is_dir() or root.is_symlink():
            return []
        return sorted(path.name for path in root.iterdir()
                      if path.is_dir() and not path.is_symlink()
                      and path.name.startswith("wi_") and self._valid_unit(path.name))

    def archive_unit(self, project: str, unit: str) -> dict:
        project, unit = validate_project(project), validate_unit(unit)
        source = self._root(project, unit)
        archive = source.parent / "archive" / unit
        if archive.is_dir() and not source.exists():
            return {"ok": True, "already": True, "path": str(archive)}
        if not source.is_dir():
            return {"ok": False, "error": f"no such unit: {project}/{unit}"}
        if archive.exists():
            raise FileExistsError(f"work-unit archive destination exists: {archive}")
        archive.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        shutil.move(str(source), str(archive))
        return {"ok": True, "path": str(archive)}

    def scan_documents(self, project: str, unit: str) -> list[dict]:
        root = self.unit_path(project, unit)
        if not root.is_dir() or root.is_symlink():
            return []
        rows = []
        for path in sorted(root.rglob("*.md")):
            if path.is_symlink():
                continue
            front = self._frontmatter(path)
            if front:
                rows.append({"file": path.relative_to(root).as_posix(), "front": front})
        return rows

    @staticmethod
    def _valid_unit(value: str) -> bool:
        try:
            validate_unit(value)
        except ValueError:
            return False
        return True

    @staticmethod
    def _frontmatter(path: Path) -> dict:
        text = path.read_text(encoding="utf-8", errors="replace")
        if not text.startswith("---\n"):
            return {}
        end = text.find("\n---", 4)
        if end < 0:
            return {}
        try:
            value = yaml.safe_load(text[4:end])
        except yaml.YAMLError:
            return {}
        return value if isinstance(value, dict) else {}

    @staticmethod
    def _render(front: dict, body: str) -> str:
        ordered = {name: front[name] for name in ("doc", "tier", "owner", "workitem_ref")
                   if name in front}
        ordered.update({name: value for name, value in front.items() if name not in ordered})
        head = yaml.safe_dump(ordered, allow_unicode=True, sort_keys=False).rstrip("\n")
        return f"---\n{head}\n---\n\n{body.lstrip(chr(10))}"


__all__ = ["StorageWorkUnitRepository"]
