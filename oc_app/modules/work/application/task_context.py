"""Task execution-record coordination behind the public Work facade."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher

from oc_app.kernel.references import (
    StableReferenceError, task_context_ref, task_id_from_ref, task_ref,
)

from ..policies import (
    MANAGED_CONTEXT_DOCUMENTS,
    completion_decision as decide_completion,
    direct_handoff_sources,
)


@dataclass(slots=True)
class TaskContextApplication:
    """Coordinate Work policy with each Task's own Context files.

    ``get_task`` returns the projected Task and ``require_task`` the stored one;
    both authorize the caller at the Task's scope.
    """

    storage: Any
    get_task: Callable[[str], dict]
    require_task: Callable[..., dict]
    normalize_task_id: Callable[[object], str]
    changes: ChangePublisher | None = None

    def ensure_storage(self) -> None:
        """Fail fast when durable Task Context storage is unavailable."""

        self._store()

    def list(self, subject_ref: str, *, path: str = "", limit: int = 200) -> dict:
        task_id = self._subject(subject_ref, write=False)
        return self._store().list(task_id, path, limit=limit)

    def read(
        self, subject_ref: str, *, ref: str, byte_budget: int = 262_144,
    ) -> dict:
        task_id = self._subject(subject_ref, write=False)
        return self._store().read(
            task_id, self._path(task_id, ref), byte_budget=byte_budget,
        )

    def write(
        self, subject_ref: str, *, ref: str, body: str,
        expected_etag: str | None = None,
    ) -> dict:
        task_id = self._subject(subject_ref, write=True)
        path = self._path(task_id, ref)
        if path in MANAGED_CONTEXT_DOCUMENTS:
            raise PermissionError(f"{path} is managed by the Task workflow")
        result = self._store().write(task_id, path, body, expected_etag=expected_etag)
        emit_change(self.changes, "work", task_id, outcome=result)
        return result

    def append(
        self, subject_ref: str, *, destination: str, body: str,
        title: str | None = None, expected_etag: str | None = None,
    ) -> dict:
        task_id = self._subject(subject_ref, write=True)
        path = self._path(task_id, destination)
        if path in MANAGED_CONTEXT_DOCUMENTS:
            raise PermissionError(f"{path} is managed by the Task workflow")
        result = self._store().append(
            task_id, path, body, title=title, expected_etag=expected_etag,
        )
        emit_change(self.changes, "work", task_id, outcome=result)
        return result

    def prepare(self, task_id: str) -> dict:
        """Rebuild direct predecessor findings before an Agent starts the Task.

        A dependency the caller cannot read contributes nothing.
        """

        self.require_task(task_id, action="update")
        task = self.get_task(task_id)
        findings: dict[str, dict] = {}
        dependencies = task.get("effective_dependencies", task.get("dependencies")) or ()
        for dependency in dependencies:
            upstream_id = self.normalize_task_id(dependency)
            try:
                findings[upstream_id] = self.read(task_ref(upstream_id), ref="findings.md")
            except (FileNotFoundError, KeyError, PermissionError):
                continue
        sources = [
            {**row, "task_ref": task_ref(row["task_id"])}
            for row in direct_handoff_sources(dependencies, findings)
        ]
        lines = [
            "# Inherited context",
            "",
            "> Derived by OC from the findings of direct dependency Tasks. Do not edit.",
        ]
        if not dependencies:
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
        written = self.write_managed(str(task["id"]), "inherited.md", body)
        return {
            "task_ref": task["ref"],
            "context_ref": task["context_ref"],
            "inherited_ref": written["ref"],
            "dependencies": len(dependencies),
            "sources": [
                {key: value for key, value in source.items() if key != "content"}
                for source in sources
            ],
        }

    def completion(self, task_id: str, outcome: str = "succeeded") -> dict:
        task = self.get_task(task_id)
        try:
            view = self.view(task, byte_budget=262_144)
        except (FileNotFoundError, RuntimeError, ValueError):
            view = {"context_ref": task["context_ref"], "documents": []}
        return {"task_ref": task["ref"], **decide_completion(view, outcome=outcome)}

    def view(self, task: dict, byte_budget: int = 262_144) -> dict:
        """The managed documents of one projected Task the caller already read."""

        task_id = str(task["id"])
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
                selected = self._store().read(task_id, name, byte_budget=remaining)
            except FileNotFoundError:
                selected = None
            if selected is None:
                documents.append({
                    "name": name, "edge": edge, "audience": audience,
                    "managed": managed, "present": False,
                    "ref": task_context_ref(task_id, name),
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
            "task_ref": task["ref"],
            "root_task_id": (task.get("dag") or {}).get("root_id"),
            "scope": "task",
            "trust": "archived" if task.get("status") == "archived" else "working",
            "context_ref": task["context_ref"],
            "documents": documents,
        }

    def write_managed(self, task_id: str, path: str, body: str) -> dict:
        result = self._store().write(task_id, path, body, expected_etag=None)
        emit_change(self.changes, "work", task_id, outcome=result)
        return result

    def read_managed(self, task_id: str, path: str, *, byte_budget: int) -> dict:
        return self._store().read(task_id, path, byte_budget=byte_budget)

    def _subject(self, subject_ref: str, *, write: bool) -> str:
        try:
            task_id = task_id_from_ref(subject_ref)
        except StableReferenceError as error:
            raise ValueError("TaskContext subject_ref must be a work://task/{id} ref") from error
        task = self.require_task(task_id, action="update" if write else "read")
        if write and task.get("status") == "archived":
            raise PermissionError(f"archived Task context is read-only: {task_ref(task_id)}")
        return task_id

    def _store(self):
        if self.storage is None:
            raise RuntimeError("TaskContext storage is not configured")
        return self.storage

    @staticmethod
    def _path(task_id: str, ref: str) -> str:
        prefix = f"{task_context_ref(task_id)}/"
        value = str(ref)
        if value.startswith(prefix):
            return value[len(prefix):]
        if "://" in value:
            raise PermissionError("context ref belongs to another Task")
        return value.strip("/")


__all__ = ["TaskContextApplication"]
