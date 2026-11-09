"""Thin Kanboard JSON-RPC adapter with no local Task lifecycle copy."""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from datetime import datetime, timezone

from kanboard import Client

from ..domain import WorkConflictError
from .projection import META_KEYS as _META, board_for, task_document


_COLUMN_BY_STATUS = {
    "todo": "Backlog",
    "running": "Work in progress",
    "blocked": "Blocked",
    "done": "Done",
}
_STATUS_BY_COLUMN = {
    "backlog": "todo",
    "ready": "todo",
    "work in progress": "running",
    "in progress": "running",
    "blocked": "blocked",
    "done": "done",
}


class KanboardWorkStore:
    def __init__(self, client_factory: Callable[[], object] | None = None) -> None:
        self._client_factory = client_factory or self._client

    board_for = staticmethod(board_for)

    @staticmethod
    def _client() -> Client:
        token = os.environ.get("KANBOARD_API_TOKEN", "")
        if not token:
            raise RuntimeError("KANBOARD_API_TOKEN is required")
        return Client(
            os.environ.get("KANBOARD_URL", "http://oc-kanboard/jsonrpc.php"),
            "jsonrpc", token, timeout=30,
        )

    def _project(self, kb, project: str, *, create: bool = False) -> dict | None:
        board = self.board_for(project)
        selected = next(
            (row for row in kb.get_all_projects() or [] if row.get("name") == board),
            None,
        )
        if selected is None and create:
            project_id = kb.create_project(name=board)
            if not project_id:
                raise RuntimeError("Kanboard createProject failed")
            selected = kb.get_project_by_id(project_id=int(project_id))
        if selected is not None:
            self._ensure_columns(kb, int(selected["id"]))
        return selected

    @staticmethod
    def _ensure_columns(kb, project_id: int) -> None:
        columns = {str(row.get("title") or "") for row in kb.get_columns(project_id=project_id) or []}
        for title in ("Backlog", "Work in progress", "Blocked", "Done"):
            if title not in columns and not kb.add_column(project_id=project_id, title=title):
                raise RuntimeError(f"Kanboard could not create required column: {title}")

    @staticmethod
    def _columns(kb, project_id: int) -> dict[str, int]:
        return {str(row["title"]): int(row["id"])
                for row in kb.get_columns(project_id=project_id) or []}

    @staticmethod
    def _metadata(kb, task_id: str) -> dict:
        return dict(kb.get_task_metadata(task_id=int(task_id)) or {})

    @staticmethod
    def _save_metadata(kb, task_id: str, metadata: dict) -> None:
        values = {key: str(value) for key, value in metadata.items() if key in _META}
        if values and not kb.save_task_metadata(task_id=int(task_id), values=values):
            raise RuntimeError("Kanboard saveTaskMetadata failed")

    @staticmethod
    def _dependencies(kb, task_id: str) -> list[str]:
        return [
            str(row["task_id"])
            for row in kb.get_all_task_links(task_id=int(task_id)) or []
            if row.get("label") == "is blocked by"
        ]

    def _task(self, kb, task: dict, project: str) -> dict:
        task_id = str(task["id"])
        metadata = self._metadata(kb, task_id)
        active = int(task.get("is_active", 1)) == 1
        status = "archived" if not active else _STATUS_BY_COLUMN.get(
            str(task.get("column_name") or task.get("column_title") or "").lower(),
            "todo",
        )
        if active and not (task.get("column_name") or task.get("column_title")):
            # getTask returns column_id but not consistently the title.
            project_row = self._project(kb, project)
            columns = {int(value): key for key, value in self._columns(kb, int(project_row["id"])).items()}
            status = _STATUS_BY_COLUMN.get(
                str(columns.get(int(task.get("column_id") or 0), "")).lower(), "todo"
            )
        return task_document(
            project=project, task_id=task_id,
            title=str(task.get("title") or ""),
            description=str(task.get("description") or ""),
            status=status, metadata=metadata,
            dependencies=self._dependencies(kb, task_id),
            revision=str(task.get("date_modification") or ""),
        )

    def ensure_project(self, project: str) -> dict:
        with self._client_factory() as kb:
            selected = self._project(kb, project, create=True)
            return {"ok": True, "project": project, "board": selected["name"]}

    def list_tasks(self, project: str, *, include_archived: bool = False) -> list[dict]:
        with self._client_factory() as kb:
            selected = self._project(kb, project)
            if selected is None:
                return []
            rows = list(kb.get_all_tasks(project_id=int(selected["id"]), status_id=1) or [])
            if include_archived:
                rows += list(kb.get_all_tasks(project_id=int(selected["id"]), status_id=0) or [])
            return [self._task(kb, task, project) for task in rows]

    def get_task(self, project: str, task_id: str) -> dict | None:
        with self._client_factory() as kb:
            selected = self._project(kb, project)
            task = kb.get_task(task_id=int(task_id))
            if selected is None or not task or int(task.get("project_id") or 0) != int(selected["id"]):
                return None
            return self._task(kb, task, project)

    def create_task(self, project: str, *, title: str, description: str,
                    dependencies: list[str], metadata: dict) -> dict:
        with self._client_factory() as kb:
            selected = self._project(kb, project, create=True)
            key = metadata.get("oc_idempotency_key")
            if key:
                for task in kb.get_all_tasks(project_id=int(selected["id"]), status_id=1) or []:
                    found = self._metadata(kb, str(task["id"]))
                    if found.get("oc_idempotency_key") == key:
                        return {"ok": True, "deduped": True,
                                "task": self._task(kb, task, project)}
            task_id = kb.create_task(
                title=title, description=description, project_id=int(selected["id"]),
                column_id=self._columns(kb, int(selected["id"]))["Backlog"],
            )
            if not task_id:
                raise RuntimeError("Kanboard createTask failed")
            try:
                self._save_metadata(kb, str(task_id), metadata)
                for dependency in dependencies:
                    if not kb.create_task_link(
                        task_id=int(task_id), opposite_task_id=int(dependency), link_id=3
                    ):
                        raise RuntimeError("Kanboard createTaskLink failed")
            except Exception:
                kb.close_task(task_id=int(task_id))
                raise
            task = kb.get_task(task_id=int(task_id))
            return {"ok": True, "deduped": False, "task": self._task(kb, task, project)}

    @staticmethod
    def _verify_revision(task: dict, expected: str | None) -> None:
        if expected is not None and str(task.get("date_modification") or "") != str(expected):
            raise WorkConflictError(
                f"revision conflict: expected {expected}, found {task.get('date_modification')}"
            )

    def update_task(self, project: str, task_id: str, *, title: str | None,
                    description: str | None, metadata: dict,
                    expected_revision: str | None) -> dict:
        with self._client_factory() as kb:
            selected = self._project(kb, project)
            task = kb.get_task(task_id=int(task_id))
            if selected is None or not task or int(task.get("project_id") or 0) != int(selected["id"]):
                raise KeyError(task_id)
            self._verify_revision(task, expected_revision)
            changes = {"id": int(task_id)}
            if title is not None:
                changes["title"] = title
            if description is not None:
                changes["description"] = description
            if len(changes) > 1 and not kb.update_task(**changes):
                raise RuntimeError("Kanboard updateTask failed")
            self._save_metadata(kb, task_id, metadata)
            return {"ok": True, "task": self._task(kb, kb.get_task(task_id=int(task_id)), project)}

    def move_task(self, project: str, task_id: str, *, status: str,
                  expected_revision: str | None) -> dict:
        with self._client_factory() as kb:
            selected = self._project(kb, project)
            task = kb.get_task(task_id=int(task_id))
            if selected is None or not task or int(task.get("project_id") or 0) != int(selected["id"]):
                raise KeyError(task_id)
            self._verify_revision(task, expected_revision)
            column = self._columns(kb, int(selected["id"]))[_COLUMN_BY_STATUS[status]]
            if int(task.get("column_id") or 0) != column and not kb.move_task_position(
                project_id=int(selected["id"]), task_id=int(task_id), column_id=column,
                position=1, swimlane_id=int(task.get("swimlane_id") or 1),
            ):
                raise RuntimeError("Kanboard moveTaskPosition failed")
            return {"ok": True, "task": self._task(kb, kb.get_task(task_id=int(task_id)), project)}

    def replace_dependencies(self, project: str, task_id: str,
                             dependencies: list[str]) -> dict:
        with self._client_factory() as kb:
            selected = self._project(kb, project)
            task = kb.get_task(task_id=int(task_id))
            if selected is None or not task or int(task.get("project_id") or 0) != int(selected["id"]):
                raise KeyError(task_id)
            current = [row for row in kb.get_all_task_links(task_id=int(task_id)) or []
                       if row.get("label") == "is blocked by"]
            current_ids = {str(row["task_id"]) for row in current}
            target = set(dependencies)
            for row in current:
                if str(row["task_id"]) not in target and not kb.remove_task_link(
                    task_link_id=int(row["id"])
                ):
                    raise RuntimeError("Kanboard removeTaskLink failed")
            for dependency in target - current_ids:
                if not kb.create_task_link(
                    task_id=int(task_id), opposite_task_id=int(dependency), link_id=3
                ):
                    raise RuntimeError("Kanboard createTaskLink failed")
            return {"ok": True, "task": self._task(kb, kb.get_task(task_id=int(task_id)), project)}

    def archive_task(self, project: str, task_id: str) -> dict:
        if self.get_task(project, task_id) is None:
            raise KeyError(task_id)
        with self._client_factory() as kb:
            if not kb.close_task(task_id=int(task_id)):
                raise RuntimeError("Kanboard closeTask failed")
        return {"ok": True, "task_id": task_id, "status": "archived"}

    def add_comment(self, project: str, task_id: str, body: str, author: str) -> dict:
        if self.get_task(project, task_id) is None:
            raise KeyError(task_id)
        with self._client_factory() as kb:
            comment_id = kb.create_comment(
                task_id=int(task_id), user_id=1,
                content=f"<!-- oc:author={author} -->\n{body}",
            )
            if not comment_id:
                raise RuntimeError("Kanboard createComment failed")
            return {"ok": True, "comment_id": str(comment_id)}

    def list_comments(self, project: str, task_id: str) -> list[dict]:
        if self.get_task(project, task_id) is None:
            raise KeyError(task_id)
        with self._client_factory() as kb:
            rows = kb.get_all_comments(task_id=int(task_id)) or []
        return [_comment(row) for row in sorted(rows, key=lambda row: int(row.get("id") or 0))]


_AUTHOR = re.compile(r"\A<!-- oc:author=(?P<author>[^\n]*?) -->\n")


def _comment(row: dict) -> dict:
    """Project one Kanboard comment back to the author and body OC wrote."""
    content = str(row.get("comment") or "")
    marker = _AUTHOR.match(content)
    created = row.get("date_creation")
    return {
        "comment_id": str(row.get("id")),
        "author": marker.group("author") if marker else None,
        "body": content[marker.end():] if marker else content,
        "created_at": (
            datetime.fromtimestamp(int(created), timezone.utc).isoformat().replace("+00:00", "Z")
            if created else None
        ),
    }


__all__ = ["KanboardWorkStore"]
