"""Task execution-record coordination behind the public Work facade."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from oc_app.kernel.references import task_context_ref

from ..policies import (
    MANAGED_CONTEXT_DOCUMENTS,
    completion_decision as decide_completion,
    direct_handoff_sources,
)


@dataclass(slots=True)
class TaskContextApplication:
    """Coordinate Work policy with Task Resources in the owning Project."""

    storage: Any
    get_task: Callable[[str, str], dict]
    normalize_project: Callable[[str], str]
    normalize_task_id: Callable[[object], str]
    require_task: Callable[[str, str], dict]
    authorize_project: Callable[[str, bool], None] | None = None

    def ensure_storage(self) -> None:
        """Fail fast when durable Task Context storage is unavailable."""

        self._store()

    def list(self, subject_ref: str, *, path: str = "", limit: int = 200) -> dict:
        project, task_id, _task = self._subject(subject_ref, write=False)
        return self._store().list(project, task_id, path, limit=limit)

    def read(
        self, subject_ref: str, *, ref: str, byte_budget: int = 262_144,
    ) -> dict:
        project, task_id, _task = self._subject(subject_ref, write=False)
        return self._store().read(
            project, task_id, self._path(project, task_id, ref),
            byte_budget=byte_budget,
        )

    def write(
        self, subject_ref: str, *, ref: str, body: str,
        expected_etag: str | None = None,
    ) -> dict:
        project, task_id, _task = self._subject(subject_ref, write=True)
        path = self._path(project, task_id, ref)
        if path in MANAGED_CONTEXT_DOCUMENTS:
            raise PermissionError(f"{path} is managed by the Task workflow")
        return self._store().write(
            project, task_id, path, body, expected_etag=expected_etag,
        )

    def append(
        self, subject_ref: str, *, destination: str, body: str,
        title: str | None = None, expected_etag: str | None = None,
    ) -> dict:
        project, task_id, _task = self._subject(subject_ref, write=True)
        path = self._path(project, task_id, destination)
        if path in MANAGED_CONTEXT_DOCUMENTS:
            raise PermissionError(f"{path} is managed by the Task workflow")
        return self._store().append(
            project, task_id, path, body, title=title,
            expected_etag=expected_etag,
        )

    def prepare(self, project: str, task_id: str) -> dict:
        """Rebuild direct predecessor findings before a Task Session starts."""

        slug = self.normalize_project(project)
        self._authorize(slug, True)
        task = self.get_task(slug, task_id)
        findings: dict[str, dict] = {}
        for dependency in task.get("dependencies") or ():
            upstream_id = self.normalize_task_id(dependency)
            try:
                findings[upstream_id] = self.read(
                    f"kanban://{slug}/_work/{upstream_id}", ref="findings.md",
                )
            except FileNotFoundError:
                continue
        sources = [
            {**row, "task_ref": f"kanban://{slug}/_work/{row['task_id']}"}
            for row in direct_handoff_sources(task.get("dependencies") or (), findings)
        ]
        lines = [
            "# Inherited context",
            "",
            "> Derived by OC from the findings of direct dependency Tasks. Do not edit.",
        ]
        if not task.get("dependencies"):
            lines.extend(("", "This Task has no dependencies."))
        elif not sources:
            lines.extend(("", "No direct dependency has published findings yet."))
        else:
            for source in sources:
                lines.extend((
                    "", f"## Task #{source['task_id']}", "",
                    f"Source: {source['finding_ref']}", "", source["content"],
                ))
        body = "\n".join(lines).rstrip() + "\n"
        written = self.write_managed(slug, str(task["id"]), "inherited.md", body)
        task_ref = str(task.get("ref") or f"kanban://{slug}/_work/{task['id']}")
        return {
            "task_ref": task_ref,
            "context_ref": task.get("context_ref")
            or task_context_ref(slug, str(task["id"])),
            "inherited_ref": written["ref"],
            "dependencies": len(task.get("dependencies") or ()),
            "sources": [
                {key: value for key, value in source.items() if key != "content"}
                for source in sources
            ],
        }

    def completion(self, project: str, task_id: str) -> dict:
        slug = self.normalize_project(project)
        self._authorize(slug, False)
        task = self.get_task(slug, task_id)
        try:
            view = self.view(slug, str(task["id"]), byte_budget=262_144)
        except (FileNotFoundError, RuntimeError, ValueError):
            view = {
                "context_ref": task.get("context_ref")
                or task_context_ref(slug, str(task["id"])),
                "documents": [],
            }
        return {
            "task_ref": str(
                task.get("ref") or f"kanban://{slug}/_work/{task['id']}"
            ),
            **decide_completion(view),
        }

    def view(
        self, project: str, task_id: str, byte_budget: int = 262_144,
    ) -> dict:
        slug = self.normalize_project(project)
        self._authorize(slug, False)
        task = self.get_task(slug, task_id)
        task_ref = str(task.get("ref") or f"kanban://{slug}/_work/{task['id']}")
        remaining = max(0, min(int(byte_budget), 1_048_576))
        documents = []
        definitions = [
            ("brief.md", "contract", "agent", True),
            ("inherited.md", "inherited", "agent", True),
            ("notes.md", "notes", "agent", False),
            ("findings.md", "findings", "human+downstream", False),
            ("acceptance.md", "acceptance", "human", False),
        ]
        if (task.get("dag") or {}).get("role") == "root":
            definitions.insert(0, ("spec.md", "spec", "human+downstream", True))
        for name, edge, audience, managed in definitions:
            try:
                selected = self._store().read(
                    slug, str(task["id"]), name, byte_budget=remaining,
                )
            except FileNotFoundError:
                selected = None
            if selected is None:
                documents.append({
                    "name": name, "edge": edge, "audience": audience,
                    "managed": managed, "present": False,
                    "ref": f"{task_context_ref(slug, str(task['id']))}/{name}",
                    "content": "", "bytes": 0, "etag": None, "truncated": False,
                })
                continue
            content = str(selected.get("content") or "")
            remaining = max(0, remaining - len(content.encode("utf-8")))
            documents.append({
                "name": name, "edge": edge, "audience": audience,
                "managed": managed, "present": True, **selected,
            })
        return {
            "schema_version": "oc.task-context-view/2",
            "task_ref": task_ref,
            "root_task_id": (task.get("dag") or {}).get("root_id"),
            "scope": "task",
            "trust": "archived" if task.get("status") == "archived" else "working",
            "context_ref": task.get("context_ref")
            or task_context_ref(slug, str(task["id"])),
            "documents": documents,
        }

    def write_managed(
        self, project: str, task_id: str, path: str, body: str,
    ) -> dict:
        return self._store().write(
            project, task_id, path, body, expected_etag=None,
        )

    def read_managed(
        self, project: str, task_id: str, path: str, *, byte_budget: int,
    ) -> dict:
        return self._store().read(
            project, task_id, path, byte_budget=byte_budget,
        )

    def _subject(self, subject_ref: str, *, write: bool) -> tuple[str, str, dict]:
        value = str(subject_ref or "").strip().rstrip("/")
        if not value.startswith("kanban://"):
            raise ValueError("TaskContext subject_ref must be a kanban:// Task ref")
        project_and_task = value.removeprefix("kanban://")
        project, separator, tail = project_and_task.partition("/_work/")
        if not separator or "/" in tail:
            raise ValueError("TaskContext subject_ref must identify one _work Task")
        slug = self.normalize_project(project)
        self._authorize(slug, write)
        task_id = self.normalize_task_id(tail)
        task = self.require_task(slug, task_id)
        if write and task.get("status") == "archived":
            raise PermissionError(f"archived Task context is read-only: {value}")
        return slug, task_id, task

    def _authorize(self, project: str, write: bool) -> None:
        if self.authorize_project is not None:
            self.authorize_project(project, write)

    def _store(self):
        if self.storage is None:
            raise RuntimeError("TaskContext storage is not configured")
        return self.storage

    @staticmethod
    def _path(project: str, task_id: str, ref: str) -> str:
        prefix = f"{task_context_ref(project, task_id)}/"
        migrated_prefix = f"memory://project/{project}/tasks/{task_id}/context/"
        legacy_prefix = f"kanban://{project}/_work/{task_id}/context/"
        value = str(ref)
        if value.startswith(prefix):
            return value[len(prefix):]
        if value.startswith(migrated_prefix):
            return value[len(migrated_prefix):]
        if value.startswith(legacy_prefix):
            return value[len(legacy_prefix):]
        if "://" in value:
            raise PermissionError("context ref belongs to another Task")
        return value.strip("/")


__all__ = ["TaskContextApplication"]
