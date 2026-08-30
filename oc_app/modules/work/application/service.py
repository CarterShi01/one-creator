"""Project-scoped Task and DAG use cases with Kanboard as the only authority."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..domain import cycle_problem, graph_projection, ready_ids
from .ports import WorkStore


@dataclass(frozen=True, slots=True)
class WorkActor:
    principal_id: str
    founder: bool = False
    allowed_projects: tuple[str, ...] = ()


@dataclass(slots=True)
class WorkApplication:
    store: WorkStore
    actor: Callable[[], WorkActor]
    project_lookup: Callable[[str], dict] | None = None
    context_storage: Any | None = None

    @staticmethod
    def board_for(project: str) -> str:
        return f"{project}/_work"

    def list_tasks(self, project: str, *, include_archived: bool = False,
                   limit: int = 500) -> dict:
        slug = self._project(project)
        bounded = max(1, min(int(limit), 1000))
        tasks = self._with_ready(self.store.list_tasks(
            slug, include_archived=include_archived
        ))
        return {
            "project": slug, "board": self.board_for(slug),
            "count": min(len(tasks), bounded), "tasks": tasks[:bounded],
            "truncated": len(tasks) > bounded,
        }

    def get_task(self, project: str, task_id: str) -> dict:
        slug = self._project(project)
        selected = self.store.get_task(slug, self._task_id(task_id))
        if selected is None:
            raise KeyError(task_id)
        active = self._with_ready(self.store.list_tasks(slug, include_archived=True))
        return next(task for task in active if str(task.get("id")) == str(selected.get("id")))

    def ready_tasks(self, project: str, *, limit: int = 200) -> dict:
        slug = self._project(project)
        bounded = max(1, min(int(limit), 500))
        tasks = self._with_ready(self.store.list_tasks(slug))
        rows = [task for task in tasks if task.get("status") == "ready"]
        return {"project": slug, "board": self.board_for(slug),
                "count": min(len(rows), bounded), "tasks": rows[:bounded],
                "truncated": len(rows) > bounded}

    def task_graph(self, project: str, *, task_id: str | None = None,
                   limit: int = 1000) -> dict:
        slug = self._project(project)
        tasks = self._with_ready(self.store.list_tasks(slug))
        problem = cycle_problem(tasks)
        if problem:
            raise RuntimeError(problem)
        return graph_projection(
            tasks, project=slug, board=self.board_for(slug),
            selected=self._task_id(task_id) if task_id else None, limit=limit,
        )

    def create_task(
        self, project: str, title: str, *, description: str = "",
        dependencies: list[str] | None = None, assignee: str | None = None,
        root_task_id: str | None = None, execution_mode: str = "manual",
        lane_ref: str | None = None, hand_ref: str | None = None,
        host_selector: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict:
        slug = self._project(project)
        clean_title = str(title or "").strip()
        if not clean_title:
            raise ValueError("title is required")
        deps = list(dict.fromkeys(self._task_id(value) for value in dependencies or ()))
        current = self.store.list_tasks(slug, include_archived=True)
        self._existing_active(current, deps)
        root = self._task_id(root_task_id) if root_task_id else None
        if root:
            self._existing_active(current, [root])
        metadata = self._execution_metadata(
            assignee=assignee, root_task_id=root, execution_mode=execution_mode,
            lane_ref=lane_ref, hand_ref=hand_ref, host_selector=host_selector,
            idempotency_key=idempotency_key,
        )
        self.store.ensure_project(slug)
        return self.store.create_task(
            slug, title=clean_title, description=str(description or ""),
            dependencies=deps, metadata=metadata,
        )

    def update_task(
        self, project: str, task_id: str, *, title: str | None = None,
        description: str | None = None, assignee: str | None = None,
        execution_mode: str | None = None, lane_ref: str | None = None,
        hand_ref: str | None = None,
        host_selector: str | None = None, root_task_id: str | None = None,
        expected_revision: str | None = None,
    ) -> dict:
        slug = self._project(project)
        selected = self._require_task(slug, task_id)
        if title is not None and not str(title).strip():
            raise ValueError("title must not be empty")
        metadata = {}
        if any(value is not None for value in (
            assignee, execution_mode, lane_ref, hand_ref, host_selector, root_task_id
        )):
            if root_task_id is not None and str(root_task_id).strip():
                self._require_task(slug, root_task_id)
            metadata = self._execution_metadata(
                assignee=assignee if assignee is not None else selected.get("assignee"),
                root_task_id=(root_task_id if root_task_id is not None
                              else selected.get("root_task_id")),
                execution_mode=(execution_mode if execution_mode is not None
                                else (selected.get("execution") or {}).get("mode", "manual")),
                lane_ref=(lane_ref if lane_ref is not None
                          else (selected.get("execution") or {}).get("lane_ref")),
                hand_ref=(hand_ref if hand_ref is not None
                          else (selected.get("execution") or {}).get("hand_ref")),
                host_selector=(host_selector if host_selector is not None
                               else (selected.get("execution") or {}).get("host_selector")),
            )
        return self.store.update_task(
            slug, self._task_id(task_id),
            title=str(title).strip() if title is not None else None,
            description=str(description) if description is not None else None,
            metadata=metadata, expected_revision=expected_revision,
        )

    def move_task(self, project: str, task_id: str, status: str,
                  expected_revision: str | None = None) -> dict:
        slug = self._project(project)
        selected = self._require_task(slug, task_id)
        target = str(status or "").lower().strip()
        if target == "ready":
            target = "todo"
        if target not in {"todo", "running", "blocked", "done"}:
            raise ValueError("status must be todo, running, blocked, or done")
        if target in {"running", "done"}:
            active = self._with_ready(self.store.list_tasks(slug))
            current = next(row for row in active if row["id"] == selected["id"])
            if current.get("status") not in {"ready", "running"}:
                raise ValueError("task dependencies are not complete")
        return self.store.move_task(
            slug, self._task_id(task_id), status=target,
            expected_revision=expected_revision,
        )

    def add_dependency(self, project: str, task_id: str, depends_on: str) -> dict:
        slug = self._project(project)
        child = self._require_task(slug, task_id)
        parent = self._require_task(slug, depends_on)
        if parent.get("status") == "archived":
            raise ValueError("an archived task cannot become a dependency")
        dependencies = list(dict.fromkeys([
            *child.get("dependencies", []), self._task_id(depends_on)
        ]))
        tasks = self.store.list_tasks(slug)
        changed = [
            {**task, "dependencies": dependencies}
            if str(task.get("id")) == str(child.get("id")) else task
            for task in tasks
        ]
        if problem := cycle_problem(changed):
            raise ValueError(problem)
        return self.store.replace_dependencies(
            slug, self._task_id(task_id), dependencies
        )

    def remove_dependency(self, project: str, task_id: str, depends_on: str) -> dict:
        slug = self._project(project)
        child = self._require_task(slug, task_id)
        dependency = self._task_id(depends_on)
        dependencies = [
            value for value in child.get("dependencies", [])
            if str(value) != dependency
        ]
        return self.store.replace_dependencies(slug, child["id"], dependencies)

    def archive_task(self, project: str, task_id: str) -> dict:
        slug = self._project(project)
        selected = self._require_task(slug, task_id)
        dependants = [
            task["id"] for task in self.store.list_tasks(slug)
            if selected["id"] in task.get("dependencies", [])
        ]
        if dependants:
            raise ValueError("task is still required by: " + ", ".join(dependants))
        return self.store.archive_task(slug, selected["id"])

    def add_comment(self, project: str, task_id: str, body: str) -> dict:
        slug = self._project(project)
        self._require_task(slug, task_id)
        text = str(body or "").strip()
        if not text:
            raise ValueError("comment body is required")
        return self.store.add_comment(
            slug, self._task_id(task_id), text, self.actor().principal_id
        )

    def list_context(self, subject_ref: str, *, path: str = "", limit: int = 200) -> dict:
        project, task_id, _task = self._context_subject(subject_ref, write=False)
        return self._context_store().list(project, task_id, path, limit=limit)

    def read_context(self, subject_ref: str, *, ref: str,
                     byte_budget: int = 262_144) -> dict:
        project, task_id, _task = self._context_subject(subject_ref, write=False)
        return self._context_store().read(
            project, task_id, self._context_path(project, task_id, ref),
            byte_budget=byte_budget,
        )

    def write_context(self, subject_ref: str, *, ref: str, body: str,
                      expected_etag: str | None = None) -> dict:
        project, task_id, _task = self._context_subject(subject_ref, write=True)
        return self._context_store().write(
            project, task_id, self._context_path(project, task_id, ref), body,
            expected_etag=expected_etag,
        )

    def append_context(self, subject_ref: str, *, destination: str, body: str,
                       title: str | None = None, expected_etag: str | None = None) -> dict:
        project, task_id, _task = self._context_subject(subject_ref, write=True)
        return self._context_store().append(
            project, task_id, self._context_path(project, task_id, destination), body,
            title=title, expected_etag=expected_etag,
        )

    def _project(self, project: str) -> str:
        slug = str(project or "").removeprefix("project://").strip()
        if not slug or "/" in slug or len(slug) > 128:
            raise ValueError("project must be a project slug or project:// ref")
        actor = self.actor()
        if not actor.founder and slug not in actor.allowed_projects:
            raise PermissionError("caller is not scoped to this Project")
        if self.project_lookup is not None:
            self.project_lookup(slug)
        return slug

    def _context_subject(self, subject_ref: str, *, write: bool) -> tuple[str, str, dict]:
        value = str(subject_ref or "").strip().rstrip("/")
        if not value.startswith("kanban://"):
            raise ValueError("TaskContext subject_ref must be a kanban:// Task ref")
        project_and_task = value.removeprefix("kanban://")
        project, separator, tail = project_and_task.partition("/_work/")
        if not separator or "/" in tail:
            raise ValueError("TaskContext subject_ref must identify one _work Task")
        slug = self._project(project)
        task_id = self._task_id(tail)
        task = self._require_task(slug, task_id)
        if write and task.get("status") == "archived":
            raise PermissionError(f"archived Task context is read-only: {value}")
        return slug, task_id, task

    def _context_store(self):
        if self.context_storage is None:
            raise RuntimeError("TaskContext storage is not configured")
        return self.context_storage

    @staticmethod
    def _context_path(project: str, task_id: str, ref: str) -> str:
        prefix = f"kanban://{project}/_work/{task_id}/context/"
        value = str(ref)
        if value.startswith(prefix):
            return value[len(prefix):]
        if "://" in value:
            raise PermissionError("context ref belongs to another Task")
        return value.strip("/")

    @staticmethod
    def _task_id(value: object) -> str:
        task_id = str(value or "").strip()
        if not task_id or not task_id.isdigit():
            raise ValueError("task_id must be a Kanboard integer id")
        return task_id

    def _require_task(self, project: str, task_id: str) -> dict:
        selected = self.store.get_task(project, self._task_id(task_id))
        if selected is None:
            raise KeyError(task_id)
        return selected

    @staticmethod
    def _existing_active(tasks: list[dict], identifiers: list[str]) -> None:
        by_id = {str(task.get("id")): task for task in tasks}
        missing = [value for value in identifiers
                   if value not in by_id or by_id[value].get("status") == "archived"]
        if missing:
            raise ValueError("unknown active dependency: " + ", ".join(missing))

    @staticmethod
    def _execution_metadata(**values: object) -> dict:
        mode = str(values.get("execution_mode") or "manual").strip().lower()
        if mode not in {"manual", "automatic"}:
            raise ValueError("execution_mode must be manual or automatic")
        lane_ref = str(values.get("lane_ref") or "").strip()
        if lane_ref and not all(char.isalnum() or char in "._~-" for char in lane_ref):
            raise ValueError("lane_ref must identify an Automation Lane")
        hand_ref = str(values.get("hand_ref") or "").strip()
        if mode == "automatic" and not lane_ref and not hand_ref:
            raise ValueError("automatic Tasks require lane_ref (or legacy hand_ref)")
        if hand_ref:
            agent_id = hand_ref
            for prefix in ("omnigent-agent://", "agent://"):
                if agent_id.startswith(prefix):
                    agent_id = agent_id.removeprefix(prefix)
            if not agent_id or not all(char.isalnum() or char in "._~-" for char in agent_id):
                raise ValueError("hand_ref must identify an Omnigent Agent")
            hand_ref = f"omnigent-agent://{agent_id}"
        host_selector = str(values.get("host_selector") or "").strip()
        if host_selector and not all(char.isalnum() or char in "._~-" for char in host_selector):
            raise ValueError("host_selector must be a logical placement name")
        root = values.get("root_task_id")
        if root is not None:
            root = WorkApplication._task_id(root)
        return {
            "oc_assignee": str(values.get("assignee") or ""),
            "oc_root_task_id": root or "",
            "oc_execution_mode": mode,
            "oc_lane_ref": lane_ref,
            "oc_hand_ref": hand_ref,
            "oc_host_selector": host_selector,
            **({"oc_idempotency_key": str(values["idempotency_key"])}
               if values.get("idempotency_key") else {}),
        }

    @staticmethod
    def _with_ready(tasks: list[dict]) -> list[dict]:
        rows = [dict(task) for task in tasks]
        ready = ready_ids(rows)
        for task in rows:
            if str(task.get("id")) in ready:
                task["status"] = "ready"
        return rows


__all__ = ["WorkActor", "WorkApplication"]
