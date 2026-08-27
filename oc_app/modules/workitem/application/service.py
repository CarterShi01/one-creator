"""WorkItem application façade and side-effect orchestration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from oc_app.modules.goal.api import GoalAPI
from oc_app.modules.project.api import ProjectAPI

from . import commands, queries
from .ports import WorkItemRepository
from .runtime_ports import WorkItemRuntimePorts


@dataclass(frozen=True, slots=True)
class WorkItemActor:
    principal_id: str
    allowed_projects: tuple[str, ...] = ()
    founder: bool = False


@dataclass(slots=True)
class WorkItemApplication:
    repository: WorkItemRepository
    project_api: ProjectAPI
    goal_api: GoalAPI
    runtime: WorkItemRuntimePorts
    created_by_ref: Callable[[], str]
    clock: Callable[[], str]
    founder: Callable[[], bool]
    actor: Callable[[], WorkItemActor]
    reflux: Callable[[str], dict] | None = None
    context_workspace: Any | None = None

    def list_workitems(self, project: str | None = None) -> dict:
        rows = [row for row in self.repository.items(project) if self._readable(row)]
        manifests = [row.model_dump(mode="json") for row in rows]
        views = self.runtime.execution_views(manifests) if self.runtime.execution_views else {}
        return {"count": len(rows), "workitems": [
            {**manifest, "execution": views.get(str(manifest.get("ref") or ""))}
            for manifest in manifests
        ]}

    def get_workitem(self, workitem_ref: str) -> dict:
        item = self.repository.item(workitem_ref)
        if not self._readable(item):
            raise KeyError(workitem_ref)
        manifest = item.model_dump(mode="json")
        views = self.runtime.execution_views([manifest]) if self.runtime.execution_views else {}
        return {**manifest, "execution": views.get(str(manifest.get("ref") or ""))}

    def find_workitem(self, workitem_id: str) -> dict:
        matches = [item for item in self.repository.items(None)
                   if item.id == str(workitem_id) and self._readable(item)]
        if len(matches) != 1:
            raise KeyError(workitem_id)
        return self.get_workitem(matches[0].ref)

    def create_workitem(self, **command: Any) -> dict:
        # Resolve the runtime contract before writing so incomplete composition
        # cannot leave a pending aggregate behind.
        actor = self.created_by_ref()
        result = commands.create_workitem(
            self.repository,
            created_by_ref=actor,
            now=self.clock,
            project_exists=self._project_exists,
            goal_exists=self._goal_exists,
            **command,
        )
        item = self.repository.item(result["ref"])
        if result["deduped"]:
            return {**result, "workitem": item.model_dump(mode="json")}
        self.runtime.ensure_context_unit(item.model_dump(mode="json"), actor)

        def persist(
            manifest: dict,
            *,
            binding_state: str,
            root_card_ref: str | None,
            last_error: str | None,
        ) -> dict:
            saved = commands.bind_runtime(
                self.repository,
                workitem_ref=manifest["ref"],
                binding_state=binding_state,
                root_card_ref=root_card_ref,
                last_error=last_error,
                expected_revision=manifest["revision"],
                now=self.clock,
            )
            return self.repository.item(saved["ref"]).model_dump(mode="json")

        bound = self.runtime.bind_root(item.model_dump(mode="json"), persist)
        return {**result, "workitem": bound}

    def update_workitem(self, **command: Any) -> dict:
        self._require_write(command.get("workitem_ref"))
        return commands.update_workitem(
            self.repository, now=self.clock, goal_exists=self._goal_exists, **command
        )

    def append_ledger(self, **command: Any) -> dict:
        self._require_write(command.get("workitem_ref"))
        return commands.append_ledger(self.repository, now=self.clock, **command)

    def acknowledge_ledger(self, **command: Any) -> dict:
        self._require_write(command.get("workitem_ref"))
        return commands.acknowledge_ledger(self.repository, now=self.clock, **command)

    def request_revision(self, **command: Any) -> dict:
        self._require_write(command.get("workitem_ref"))
        return commands.request_revision(self.repository, now=self.clock, **command)

    def record_planner(self, **command: Any) -> dict:
        self._require_write(command.get("workitem_ref"))
        return commands.record_planner(self.repository, now=self.clock, **command)

    def bind_runtime(self, **command: Any) -> dict:
        self._require_write(command.get("workitem_ref"))
        return commands.bind_runtime(self.repository, now=self.clock, **command)

    def accept_workitem(self, **command: Any) -> dict:
        self._require_write(command.get("workitem_ref"))
        return commands.accept_workitem(
            self.repository,
            now=self.clock,
            card_done=self.runtime.card_done,
            orphan_gate=self.runtime.orphan_gate,
            artifact_index=self.runtime.artifact_index,
            receipt=self.runtime.receipt,
            harvest=self.runtime.harvest,
            retire_context=self.runtime.retire_context,
            **command,
        )

    def cancel_workitem(self, **command: Any) -> dict:
        self._require_write(command.get("workitem_ref"))
        return commands.cancel_workitem(
            self.repository,
            now=self.clock,
            cancel_subgraph=self.runtime.cancel_subgraph,
            receipt=self.runtime.receipt,
            retire_context=self.runtime.retire_context,
            **command,
        )

    def list_context(self, subject_ref: str, *, path: str = "", limit: int = 200) -> dict:
        item = self._context_item(subject_ref, write=False)
        return self._workspace().list_work_context(item.work_unit_ref, path=path, limit=limit)

    def read_context(self, subject_ref: str, *, ref: str, byte_budget: int = 262_144) -> dict:
        item = self._context_item(subject_ref, write=False)
        return self._workspace().read_work_context(
            item.work_unit_ref, path=self._context_path(item.work_unit_ref, ref),
            byte_budget=byte_budget)

    def write_context(self, subject_ref: str, *, ref: str, body: str,
                      expected_etag: str | None = None) -> dict:
        item = self._context_item(subject_ref, write=True)
        return self._workspace().write_work_context(
            item.work_unit_ref, path=self._context_path(item.work_unit_ref, ref),
            body=body, expected_etag=expected_etag)

    def append_context(self, subject_ref: str, *, destination: str, body: str,
                       title: str | None = None, expected_etag: str | None = None) -> dict:
        item = self._context_item(subject_ref, write=True)
        return self._workspace().append_work_context(
            item.work_unit_ref, path=self._context_path(item.work_unit_ref, destination),
            body=body, title=title, expected_etag=expected_etag)

    def start_weekly_reflux(self, run_id: str) -> dict:
        if not self.founder():
            raise PermissionError("founder role is required for weekly reflux")
        if self.reflux is None:
            raise RuntimeError("weekly reflux workflow is not configured")
        return self.reflux(run_id)

    def _project_exists(self, ref: str) -> bool:
        try:
            self.project_api.get_project(ref.removeprefix("project://"))
        except (KeyError, ValueError):
            return False
        return True

    def _goal_exists(self, ref: str) -> bool:
        try:
            self.goal_api.get_goal(ref.removeprefix("goal://"))
        except (KeyError, ValueError):
            return False
        return True

    def _readable(self, item) -> bool:
        actor = self.actor()
        if actor.founder:
            return True
        project = str(item.project_ref).removeprefix("project://")
        return project in actor.allowed_projects

    def _require_write(self, workitem_ref: object) -> None:
        item = self.repository.item(str(workitem_ref or ""))
        actor = self.actor()
        if not self._readable(item):
            # Invisible and nonexistent use the same outward shape.
            raise KeyError(str(workitem_ref or ""))
        owner = str(item.created_by_ref).removeprefix("principal://").removeprefix("agent://")
        if not actor.founder and owner != actor.principal_id:
            raise PermissionError("WorkItem is read-only for non-owners")

    def _context_item(self, subject_ref: str, *, write: bool):
        item = self.repository.item(subject_ref)
        if not self._readable(item):
            raise KeyError(subject_ref)
        if write:
            self._require_write(subject_ref)
        if write and item.status != "active":
            raise PermissionError(f"terminal WorkItem context is read-only: {subject_ref}")
        return item

    def _workspace(self):
        if self.context_workspace is None:
            raise RuntimeError("WorkItemContext workspace is not configured")
        return self.context_workspace

    @staticmethod
    def _context_path(unit_ref: str, ref: str) -> str:
        prefix = f"{unit_ref}/"
        value = str(ref)
        if value.startswith(prefix):
            return value[len(prefix):]
        if "://" in value:
            raise PermissionError("context ref belongs to another Work Unit")
        return value.strip("/")


__all__ = ["WorkItemActor", "WorkItemApplication"]
