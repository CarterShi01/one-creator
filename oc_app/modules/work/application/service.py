"""Task and DAG use cases with OC Work as the only authority.

A Task may optionally belong to a Project (ADR 0156).  A Task with a Project is
authorized at that Project's scope; a Task without one at tenant scope.  Task
ids are global, so every Task-addressed operation needs only the id; a
``project`` given with it must match the Task's own.

``project`` arguments take three forms: a slug (or ``project://`` ref),
``"none"`` for Tasks without a Project, and ``None``.  As a listing filter
``None`` means every Task the caller can see; as an association (creating a
Task or plan) ``None`` and ``"none"`` both mean "no Project".
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from re import fullmatch
from threading import Lock
from time import monotonic
from typing import Any

from oc_app.kernel.references import task_ref
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher
from oc_app.platform.change_operations import OperationEvidenceError
from oc_app.platform.owner_change_projection import ChangeRecorder, owner_mutation_scope, record_owner_change
from oc_app.modules.team.api.types import ProfileGraphVersion, same_profile_version

from ..domain import (
    annotate_dag_membership,
    cycle_problem,
    graph_projection,
    ready_ids,
    shared_root_problem,
    task_family,
    effective_dependencies, membership_problem, dependency_edges,
    WorkConflictError, WorkBoundaryMigrationRequired,
)
from ..policies.task_lease import agent_value, machine_value
from ..policies import (
    task_execution_descriptor,
)
from .ports import WorkStore
from .task_context import TaskContextApplication
from .change_projection import task_projection
from .inputs import DEFAULT_INPUT_BYTES, WorkInputs

#: The ``project`` value that selects Tasks without a Project.
NO_PROJECT = "none"


#: Separates a comment's author from the Agent connection it came through.
_VIA = "\x1f"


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
    team: Any | None = None
    project_slugs: Callable[[], tuple[str, ...]] | None = None
    planning_context_reader: Any | None = None
    input_reader: Callable[[dict, int], dict] | None = None
    input_candidates_reader: Callable[[dict, str, int], dict] | None = None
    task_is_held: Callable[[str], bool] | None = None
    clock: Callable[[], str] | None = None
    #: ``(project, action)``; ``project`` is ``None`` for tenant-scoped Tasks.
    access_authorize: Callable[[str | None, str], None] | None = None
    changes: ChangePublisher | None = None
    #: Told the Task id when a person finishes or archives a Task, so an open
    #: lease on it ends at once (wired to the lease application at assembly).
    task_closed: Callable[[str], object] | None = None
    #: The calling credential's facts (kind, label); a comment records the Agent
    #: connection it came through.
    credential: Callable[[], dict] | None = None
    record_change: ChangeRecorder | None = None
    change_batch: Callable[..., Any] | None = None
    _board_cache: tuple[float, list[dict]] | None = field(
        default=None, init=False, repr=False,
    )
    _board_cache_lock: Any = field(default_factory=Lock, init=False, repr=False)
    _task_context: TaskContextApplication = field(init=False, repr=False)

    def __post_init__(self) -> None:
        record = getattr(self.store, "set_task_change_recorder", None)
        if callable(record):
            record(self._record_native_task, enabled=lambda: self.record_change is not None,
                   mutation_context=self._native_mutation_scope)
        elif self.record_change is not None:
            raise ValueError("Work change recording requires transaction-local native before/after evidence")
        self._task_context = TaskContextApplication(
            storage=self.context_storage,
            get_task=lambda task_id: self.get_task(task_id),
            require_task=self._require_task,
            normalize_task_id=self._task_id,
            changes=self.changes,
        )

    def list_tasks(self, *, project: str | None = None, include_archived: bool = False,
                   limit: int = 500, ready: bool = False) -> dict:
        """Visible Tasks; ``ready`` keeps only those that can start now (可以开始)."""
        scopes = self._scopes(project)
        bounded = max(1, min(int(limit), 1000))
        tasks = self._scoped_tasks(scopes, include_archived=include_archived and not ready)
        if ready:
            tasks = [task for task in tasks if self._startable(task)]
        return {
            "project": self._label(project),
            "count": min(len(tasks), bounded), "tasks": tasks[:bounded],
            "truncated": len(tasks) > bounded,
        }

    @staticmethod
    def _startable(task: dict) -> bool:
        """Every dependency is done and, for an automatic Task, it can be handed out."""
        execution = task.get("execution") or {}
        return (task.get("status") == "ready"
                and not task.get("plan_pending") and not task.get("affair_control")) and (
            execution.get("mode") != "automatic"
            or (
                execution.get("materials_committed") is True
                and (
                    execution.get("dispatchable") is True
                    or (task.get("allocation") or {}).get("state") == "no_team_required"
                )
            )
        )

    def get_task(self, task_id: str, *, project: str | None = None) -> dict:
        selected = self._require_task(task_id, project=project)
        # Archived downstream links must not change the DAG identity of a live Task.
        # Archived Tasks still get a coherent historical projection when opened directly.
        tasks = self._annotated(include_archived=selected.get("status") == "archived")
        return next(
            task for task in tasks
            if str(task.get("id")) == str(selected.get("id"))
        )

    def task_view(self, task_id: str, *, project: str | None = None) -> dict:
        """One Task for the page, with ``upgrade_required`` when a pinned member changed.

        Dispatch refuses such a Task (``upgrade_required``) until the person moves it
        to the members' current versions (``upgrade_task_profiles``).
        """
        task = self.get_task(task_id, project=project)
        return {**task, "upgrade_required": self._upgrade_required(task)}

    def _upgrade_required(self, task: dict) -> bool:
        allocation = task.get("allocation")
        if self.team is None or not isinstance(allocation, dict):
            return False
        try:
            for row in allocation.get("assignments") or ():
                if row.get("graph_version") is None:
                    continue
                profile = str(row.get("profile_ref") or "").removeprefix("team/")
                current = self._resolve_plan_profile(task.get("project"), profile).get("graph_version")
                if current is not None and not same_profile_version(row.get("graph_version"), current):
                    return True
        except (LookupError, RuntimeError, TypeError, ValueError):
            return False
        return False

    def task_execution(self, task_id: str, *, project: str | None = None) -> dict:
        """Return the canonical Agent execution and publication refs for one Task."""

        task = self.get_task(task_id, project=project)
        if task.get("plan_pending") or task.get("affair_control"):
            raise ValueError("the affair is paused or its plan is not fully prepared")
        context = self.context_view(task_id)
        if not any(row["name"] == "brief.md" and row["present"] for row in context["documents"]):
            raise ValueError("task_contract_required: prepare the outcome and acceptance before Agent execution")
        self._revalidate_allocation_versions(task.get("project"), task.get("allocation"))
        if task.get("context_bindings"):
            inputs = self.read_inputs(task_id)
            if not inputs["complete"]:
                raise ValueError("required_inputs_unavailable: review the Task's selected sources")
        return task_execution_descriptor(task)

    def set_affair_control(self, task_id: str, action: str, *,
                           expected_revision: str | None = None) -> dict:
        selected = self._require_task(task_id, action="update")
        if str(selected.get("affair_root_id")) != str(selected["id"]):
            raise ValueError("affair control must name its Root")
        if action not in {"pause", "resume", "stop"}:
            raise ValueError("affair action must be pause, resume or stop")
        if selected["status"] in {"done", "archived"}:
            raise ValueError("a completed affair cannot be paused or stopped")
        result = self.store.update_task(
            str(selected["id"]), title=None, description=None,
            metadata={"oc_affair_control": "" if action == "resume" else action},
            expected_revision=expected_revision or str(selected["revision"]),
        )
        self._committed_task(result["task"], result)
        return result

    def set_context_bindings(self, task_id: str, bindings: list[dict], *,
                             expected_revision: str, project: str | None = None) -> dict:
        selected = self._require_task(task_id, project=project, action="update")
        if selected["status"] in {"running", "archived"} or (
                self.task_is_held is not None and self.task_is_held(str(selected["id"]))):
            raise ValueError("release or finish the held Task before changing its inputs")
        if str(selected["revision"]) != str(expected_revision):
            raise WorkConflictError("Task revision conflict")
        pinned = WorkInputs(self.input_reader).pin(bindings)
        for binding in pinned:
            method_version = (binding.get("version") or {}).get("graph_version")
            if not isinstance(method_version, dict):
                continue
            for assignment in (selected.get("allocation") or {}).get("assignments") or ():
                assigned_version = assignment.get("graph_version")
                if not isinstance(assigned_version, dict):
                    continue
                nodes = {assigned_version.get("node_id"), *(assigned_version.get("skill_node_ids") or ())}
                if method_version.get("node_id") not in nodes:
                    continue
                left, right = assigned_version.get("profile_digest"), method_version.get("profile_digest")
                conflicts = (method_version.get("node_id") == assigned_version.get("node_id")
                             and left and right and left != right)
                if (method_version.get("node_id") != assigned_version.get("node_id")
                        and method_version.get("generation_uuid") != assigned_version.get("generation_uuid")):
                    name = str(assignment.get("profile_ref") or "").removeprefix("team/")
                    current = self._resolve_plan_profile(selected.get("project"), name).get("graph_version")
                    conflicts = (current is None or not same_profile_version(assigned_version, current)
                                 or current.get("generation_uuid") != method_version.get("generation_uuid"))
                if conflicts:
                    raise ValueError("the selected method conflicts with this Task's pinned allocation; review an upgrade first")
        result = self.store.update_task(
            str(selected["id"]), title=None, description=None,
            metadata={"oc_context_bindings_json": json.dumps(pinned, ensure_ascii=False, sort_keys=True)},
            expected_revision=expected_revision,
        )
        self._committed_task(result["task"], result)
        return result

    def _require_editable_dependencies(self, task: dict) -> None:
        root = self.store.get_task(str(task.get("affair_root_id") or task["id"]))
        if task.get("plan_pending") or (root or {}).get("plan_pending"):
            raise ValueError("finish the exact pending plan before editing prerequisites")
        if task["status"] in {"running", "done", "archived"} or (
                self.task_is_held is not None and self.task_is_held(str(task["id"]))):
            raise ValueError("release the unfinished Task before editing prerequisites")

    def read_inputs(self, task_id: str, *, project: str | None = None,
                    byte_budget: int = DEFAULT_INPUT_BYTES) -> dict:
        selected = self._require_task(task_id, project=project)
        return WorkInputs(self.input_reader).read(
            task_ref(selected["id"]), selected.get("context_bindings") or [],
            byte_budget=byte_budget,
        )

    def input_candidates(self, task_id: str, *, query: str = "", limit: int = 32) -> dict:
        selected = self.get_task(task_id)
        if not isinstance(query, str) or len(query) > 200 or type(limit) is not int or not 1 <= limit <= 32:
            raise ValueError("input candidate query must be bounded")
        if self.input_candidates_reader is None:
            raise RuntimeError("Work input discovery is unavailable")
        return self.input_candidates_reader(selected, query, limit)

    def role_impacts(self, *, role_keys: tuple[str, ...], profile_keys: tuple[str, ...],
                     role_nodes: Mapping[str, tuple[str, ...]],
                     limit: int = 128) -> dict:
        if (type(limit) is not int or not 1 <= limit <= 128 or len(role_keys) > 128
                or not isinstance(role_nodes, Mapping) or set(role_nodes) - set(role_keys)):
            raise ValueError("role impact lookup must be bounded")
        normalized_nodes: dict[str, set[str]] = {}
        omissions = []
        for key, identities in role_nodes.items():
            if (not isinstance(key, str) or not key or not isinstance(identities, tuple)
                    or not identities or len(identities) > 129
                    or any(not isinstance(identity, str) or not identity or len(identity) > 512
                           for identity in identities)):
                raise ValueError("role impact lookup must be bounded")
            normalized_nodes[key] = set(identities)
        allocations, methods = [], []
        allocation_seen, method_seen = set(), set()
        truncated = False
        for task in self.store.list_tasks():
            try:
                self._association(task.get("project"), "read")
            except PermissionError:
                if not any(row["reason"] == "permission_limited" for row in omissions):
                    omissions.append({"owner": "work", "reason": "permission_limited"})
                continue
            for assignment in (task.get("allocation") or {}).get("assignments") or ():
                key = str(assignment.get("profile_ref") or "").removeprefix("team/")
                identity = (str(task["id"]), key)
                if key in profile_keys and identity not in allocation_seen:
                    allocation_seen.add(identity)
                    if len(allocations) >= limit:
                        truncated = True
                    else:
                        allocations.append({"ref": task_ref(task["id"]), "role": key,
                                            "version": {"revision": str(task["revision"])}})
            for binding in task.get("context_bindings") or ():
                version = (binding.get("version") or {}).get("graph_version") or {}
                for key, nodes in normalized_nodes.items():
                    identity = (str(task["id"]), key)
                    if version.get("node_id") in nodes and identity not in method_seen:
                        method_seen.add(identity)
                        if len(methods) >= limit:
                            truncated = True
                        else:
                            methods.append({"ref": task_ref(task["id"]), "role": key,
                                            "version": {"revision": str(task["revision"])}})
        return {"complete": not omissions and not truncated, "truncated": truncated,
                "allocations": allocations, "method_inputs": methods, "omissions": omissions}

    def prepare_task(self, task_id: str, acceptance: list[str], *,
                     expected_revision: str, brief: str = "") -> dict:
        selected = self._require_task(task_id, action="update")
        task_id = str(selected["id"])
        if selected["status"] in {"running", "done", "archived"} or (
                self.task_is_held is not None and self.task_is_held(str(selected["id"]))):
            raise ValueError("release the unfinished Task before preparing its contract")
        problems: list[dict] = []
        criteria = self._plan_string_list(acceptance, "acceptance", problems, required=True)
        if not isinstance(brief, str) or len(brief.encode("utf-8")) > 65_536:
            raise ValueError("brief must be text within 65536 UTF-8 bytes")
        if problems:
            raise ValueError("; ".join(row["message"] for row in problems))
        contract = {
            "title": selected["title"], "outcome": selected["description"] or selected["title"],
            "acceptance": criteria, "required_capabilities": [],
            "depends_on": selected.get("dependencies") or [], "brief": brief,
        }
        pending = "prepare:" + hashlib.sha256(json.dumps(contract, sort_keys=True).encode()).hexdigest()
        if selected.get("plan_pending") not in {None, pending}:
            raise ValueError("finish the existing pending plan before changing its contract")
        self._task_context.ensure_storage()
        if selected.get("plan_pending") != pending:
            result = self.store.update_task(
                task_id, title=None, description=None, metadata={"oc_plan_pending": pending},
                expected_revision=expected_revision,
            )
            selected = result["task"]
            self._committed_task(selected, result)
        self._task_context.write_managed(task_id, "brief.md", self._plan_brief(contract))
        if str(selected.get("affair_root_id")) == str(selected["id"]):
            spec = self._plan_spec(
                None, title=selected["title"], objective=contract["outcome"],
                success_criteria=criteria, problems=[],
            )
            self._task_context.write_managed(
                task_id, "spec.md", self._render_spec(selected.get("project"), selected["title"], spec),
            )
        task = self._publish_materials(self._require_task(task_id), clear_pending=True)
        return {"ok": True, "task": task}

    def task_graph(self, *, project: str | None = None, task_id: str | None = None,
                   limit: int = 1000) -> dict:
        scopes = self._scopes(project)
        tasks = self._scoped_tasks(scopes)
        root_id = ""
        if task_id:
            root_id, tasks = task_family(tasks, self._task_id(task_id))
        return graph_projection(
            tasks, project=self._label(project), root_id=root_id, limit=limit,
        )

    def task_board(self, *, project: str | None = None, status: str,
                   query: str = "", cursor: str | None = None,
                   limit: int = 20, level: str = "root") -> dict:
        """Return one bounded board column at the affair or execution level.

        The human-facing board defaults to Root Tasks: one card is one complete
        affair.  Internal attention projections may explicitly request every
        execution Task without creating a second Task authority.
        """
        selected_status = str(status or "").strip().lower()
        if selected_status not in {"todo", "ready", "running", "blocked", "done"}:
            raise ValueError("status must be todo, ready, running, blocked, or done")
        selected_level = str(level or "root").strip().lower()
        if selected_level not in {"root", "all"}:
            raise ValueError("level must be root or all")
        scopes = self._scopes(project)
        needle = str(query or "").strip().casefold()
        rows: list[dict] = []
        for task in self._board_tasks():
            if task.get("project") not in scopes:
                continue
            if selected_level == "root" and (task.get("dag") or {}).get("role") != "root":
                continue
            board_state = ((task.get("affair_summary") or {}).get("state")
                           if selected_level == "root" else task.get("status"))
            if board_state != selected_status:
                continue
            if needle and needle not in self._search_text(task):
                continue
            rows.append(task)
        rows.sort(key=self._board_sort_key, reverse=True)
        if cursor:
            marker = self._decode_board_cursor(cursor)
            rows = [row for row in rows if self._board_sort_key(row) < marker]
        bounded = max(1, min(int(limit), 50))
        page = rows[:bounded]
        return {
            "schema_version": "oc.task-board-column/2",
            "level": selected_level,
            "status": selected_status, "project": self._label(project),
            "query": query, "count": len(page), "total": len(rows),
            "tasks": page,
            "next_cursor": (
                self._encode_board_cursor(self._board_sort_key(page[-1]))
                if len(rows) > bounded else None
            ),
        }

    def task_dag(self, task_id: str, *, project: str | None = None,
                 limit: int = 100) -> dict:
        """Load one structurally complete Root Task DAG; never guess or truncate it."""
        selected = self._require_task(task_id, project=project)
        selected_id = str(selected["id"])
        # The active board excludes archived Tasks, but a direct historical
        # link must still reopen the completed affair and its execution DAG.
        tasks = self._annotated(include_archived=selected.get("status") == "archived")
        root_id, family = task_family(tasks, selected_id)
        bounded = max(1, min(int(limit), 100))
        if len(family) > bounded:
            raise RuntimeError(
                f"Task DAG contains {len(family)} Tasks; the complete-graph limit is {bounded}"
            )
        problem = cycle_problem(family)
        if problem:
            raise RuntimeError(problem)
        graph = graph_projection(
            family, project=selected.get("project"), root_id=root_id, limit=bounded,
        )
        graph["root_id"] = root_id
        graph["selected_id"] = selected_id
        graph["truncated"] = False
        graph["schema_version"] = "oc.task-dag/2"
        member_ids = {str(task["id"]) for task in family}
        boundary_ids = sorted({
            identity for task in family
            for identity in task.get("effective_dependencies", task.get("dependencies")) or ()
            if identity not in member_ids
        })
        boundaries = []
        for identity in boundary_ids:
            try:
                parent = self._require_task(identity)
            except (KeyError, PermissionError):
                boundaries.append({"ref": task_ref(identity), "available": False})
            else:
                boundaries.append({
                    "ref": task_ref(identity), "id": identity, "title": parent["title"],
                    "status": parent["status"], "available": True,
                })
        graph["external_prerequisites"] = boundaries
        return graph

    @staticmethod
    def _search_text(task: dict) -> str:
        return " ".join((
            str(task.get("title") or ""), str(task.get("description") or ""),
            str(task.get("assignee") or ""), str(task.get("project") or ""),
        )).casefold()

    @staticmethod
    def _board_sort_key(task: dict) -> tuple[int, str, int]:
        revision = str(task.get("revision") or "0")
        task_id = str(task.get("id") or "0")
        return (
            int(revision) if revision.isdigit() else 0,
            str(task.get("project") or ""),
            int(task_id) if task_id.isdigit() else 0,
        )

    @staticmethod
    def _encode_board_cursor(marker: tuple[int, str, int]) -> str:
        raw = json.dumps(marker, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    @staticmethod
    def _decode_board_cursor(cursor: str) -> tuple[int, str, int]:
        try:
            raw = base64.urlsafe_b64decode(str(cursor) + "=" * (-len(str(cursor)) % 4))
            value = json.loads(raw)
            if (not isinstance(value, list) or len(value) != 3
                    or not isinstance(value[0], int) or not isinstance(value[1], str)
                    or not isinstance(value[2], int)):
                raise ValueError
            return value[0], value[1], value[2]
        except (ValueError, TypeError, json.JSONDecodeError, binascii.Error) as error:
            raise ValueError("invalid Task board cursor") from error

    def planning_context(self, *, project: str | None = None, task_id: str | None = None,
                         task_limit: int = 200,
                         context_byte_budget: int = 262_144) -> dict:
        """Return the live evidence needed to plan without creating shadow state.

        The plan's Tasks belong to *project*, or to no Project when it is
        ``None`` or ``"none"``.
        """
        slug = self._association(project, "read")
        scope = self._scope_value(slug)
        roster = (self.team.list_roster().get("roles", [])
                  if self.team is not None and callable(getattr(self.team, "list_roster", None))
                  else [])
        applicable = [
            {"name": str(row["name"]),
             "description": str(row.get("description") or ""),
             "role_ref": f"team/{row['name']}"} for row in roster
            if isinstance(row, dict) and row.get("project") in {"*", slug}
            and str(row.get("name") or "")
        ]
        result = {
            "schema_version": "oc.planning-context/2",
            "project": slug,
            "existing_work": self.list_tasks(project=scope, limit=task_limit),
            "team": {
                "count": len(applicable),
                "profiles": applicable,
                "discovery_contract": {
                    "phase_1": "Shortlist Profile role_ref values using descriptions only.",
                    "phase_2": (
                        "Call contexture_inspect with candidate refs; follow returned "
                        "routing-card refs only when more depth is needed."
                    ),
                    "forbidden": ["contexture_open", "contexture_invoke"],
                },
            },
        }
        if task_id is not None:
            task = self.get_task(task_id, project=scope)
            result["target_task"] = {
                "task": task,
                "context": self.context_view(
                    str(task["id"]), byte_budget=context_byte_budget,
                ),
            }
            root_id, members = task_family(self._annotated(), str(task["id"]))
            result["target_task"]["affair_ref"] = task_ref(root_id)
            result["target_task"]["member_revisions"] = {
                str(member["id"]): str(member["revision"]) for member in members
            }
        if self.planning_context_reader is not None and slug is not None:
            result["context_closure"] = self.planning_context_reader(
                slug, context_byte_budget,
            )
        return result

    def validate_plan(
        self, tasks: list[dict], *, root_key: str, project: str | None = None,
        advisors: list[str] | None = None, spec: dict | None = None,
        inspection: dict | None = None,
        target_task_id: str | None = None, expected_revision: str | None = None,
        prerequisites: list[str] | None = None,
        member_revisions: dict[str, str] | None = None,
    ) -> dict:
        """Validate a complete affair whose final acceptance Task is ``root_key``."""
        slug = self._association(project, "read")
        problems: list[dict] = []
        if target_task_id is not None:
            target = self.get_task(target_task_id, project=self._scope_value(slug))
            if target["dag"]["role"] != "root":
                problems.append({"path": "target_task_id", "message": "split the affair Root, not a member"})
            if not expected_revision:
                problems.append({"path": "expected_revision", "message": "the existing Root revision is required"})
            _, members = task_family(self._annotated(), str(target["id"]))
            if member_revisions is None and (
                    len(members) == 1 or target.get("plan_pending") or target.get("plan_receipt_ref")):
                member_revisions = {str(target["id"]): str(expected_revision or "")}
            if (not isinstance(member_revisions, dict)
                    or any(not isinstance(key, str) or not key.isdigit()
                           or not isinstance(value, str) or not value.isdigit()
                           for key, value in member_revisions.items())):
                problems.append({"path": "member_revisions", "message": "supply the reviewed affair member revisions from planning context"})
        prerequisite_ids = self._plan_string_list(prerequisites or [], "prerequisites", problems)
        for identity in prerequisite_ids:
            prerequisite = self.get_task(identity)
            if prerequisite["dag"]["role"] != "root" or prerequisite["status"] == "archived":
                problems.append({"path": "prerequisites", "message": "an affair prerequisite must be an active Root"})
        normalized: list[dict] = []
        seen: set[str] = set()
        selected_root = str(root_key or "").strip()
        if (not selected_root
                or fullmatch(r"[A-Za-z0-9][A-Za-z0-9._~-]{0,63}", selected_root) is None):
            problems.append({
                "path": "root_key",
                "message": "root_key must identify the final acceptance Task",
            })

        if not isinstance(tasks, list) or not tasks:
            problems.append({"path": "tasks", "message": "at least one Task is required"})
            task_rows: list[object] = []
        elif len(tasks) > 100:
            problems.append({"path": "tasks", "message": "a plan may contain at most 100 Tasks"})
            task_rows = list(tasks[:100])
        else:
            task_rows = list(tasks)

        for index, raw in enumerate(task_rows):
            path = f"tasks[{index}]"
            if not isinstance(raw, dict):
                problems.append({"path": path, "message": "Task must be an object"})
                continue
            key = str(raw.get("key") or "").strip()
            title = str(raw.get("title") or "").strip()
            outcome = str(raw.get("outcome") or "").strip()
            mode = str(raw.get("execution_mode") or "manual").strip().lower()
            brief = str(raw.get("brief") or "").strip()
            if not key or fullmatch(r"[A-Za-z0-9][A-Za-z0-9._~-]{0,63}", key) is None:
                problems.append({
                    "path": f"{path}.key",
                    "message": "key must be 1-64 URL-safe characters",
                })
            elif key in seen:
                problems.append({"path": f"{path}.key", "message": f"duplicate key: {key}"})
            seen.add(key)
            if not title:
                problems.append({"path": f"{path}.title", "message": "title is required"})
            if not outcome:
                problems.append({"path": f"{path}.outcome", "message": "outcome is required"})
            if mode not in {"manual", "automatic"}:
                problems.append({
                    "path": f"{path}.execution_mode",
                    "message": "execution_mode must be manual or automatic",
                })
            acceptance = self._plan_string_list(
                raw.get("acceptance"), f"{path}.acceptance", problems,
                required=True,
            )
            capabilities = self._plan_string_list(
                raw.get("required_capabilities", []),
                f"{path}.required_capabilities", problems,
            )
            dependencies = self._plan_string_list(
                raw.get("depends_on", []), f"{path}.depends_on", problems,
            )
            if len(dependencies) != len(set(dependencies)):
                problems.append({
                    "path": f"{path}.depends_on",
                    "message": "dependency keys must be unique",
                })

            allocation = self._normalize_allocation(
                slug, raw.get("allocation"), legacy_assignee=raw.get("assignee"),
                execution_mode=mode, path=f"{path}.allocation", problems=problems,
            )
            lead = next((row for row in allocation["assignments"]
                         if row["participation"] == "lead"), None)
            hand = ""
            if lead is not None and mode == "automatic":
                try:
                    hand = str(self._resolve_plan_profile(
                        slug, str(lead["profile_ref"]).removeprefix("team/"),
                    )["hand"])
                except (KeyError, PermissionError, RuntimeError, TypeError, ValueError) as error:
                    problems.append({"path": f"{path}.allocation", "message": str(error)})
            normalized.append({
                "key": key,
                "title": title,
                "outcome": outcome,
                "acceptance": acceptance,
                "required_capabilities": capabilities,
                "depends_on": dependencies,
                "allocation": allocation,
                "assignee": (
                    str(lead["profile_ref"]).removeprefix("team/")
                    if lead is not None and mode == "automatic" else None
                ),
                "execution_mode": mode,
                "hand": hand or None,
                "dispatchable": bool(
                    mode != "automatic"
                    or lead is not None
                ),
                **({"brief": brief} if brief else {}),
            })

        keys = {row["key"] for row in normalized if row["key"]}
        if selected_root and selected_root not in keys:
            problems.append({
                "path": "root_key",
                "message": f"unknown Root Task key: {selected_root}",
            })
        for index, row in enumerate(normalized):
            for dependency in row["depends_on"]:
                if dependency == row["key"]:
                    problems.append({
                        "path": f"tasks[{index}].depends_on",
                        "message": "a Task cannot depend on itself",
                    })
                elif dependency not in keys:
                    problems.append({
                        "path": f"tasks[{index}].depends_on",
                        "message": f"unknown Task key: {dependency}",
                    })
        if keys and not any("duplicate key" in item["message"] for item in problems):
            if cycle := self._plan_cycle(normalized):
                problems.append({"path": "tasks", "message": "dependency cycle: " + " -> ".join(cycle)})
            else:
                dependency_keys = {
                    dependency for row in normalized for dependency in row["depends_on"]
                }
                sinks = sorted(keys - dependency_keys)
                if sinks != [selected_root]:
                    problems.append({
                        "path": "root_key",
                        "message": (
                            "the Task DAG must have exactly one final Root Task; "
                            f"found terminal keys: {', '.join(sinks) or 'none'}"
                        ),
                    })

        advisor_rows: list[dict] = []
        advisor_names: list[str] = []
        advisor_values: list[object]
        if advisors is not None and not isinstance(advisors, list):
            problems.append({"path": "advisors", "message": "advisors must be a list"})
            advisor_values = []
        else:
            advisor_values = list(advisors or [])
        for index, value in enumerate(advisor_values):
            if not isinstance(value, str):
                problems.append({
                    "path": f"advisors[{index}]", "message": "Profile name must be a string",
                })
                continue
            name = str(value or "").strip()
            if not name:
                problems.append({"path": f"advisors[{index}]", "message": "Profile name is required"})
                continue
            if name in advisor_names:
                problems.append({"path": f"advisors[{index}]", "message": f"duplicate advisor: {name}"})
                continue
            advisor_names.append(name)
            try:
                advisor_rows.append(self._resolve_plan_profile(slug, name))
            except (KeyError, PermissionError, RuntimeError, TypeError, ValueError) as error:
                problems.append({"path": f"advisors[{index}]", "message": str(error)})

        inspection_evidence = self._plan_inspection(
            slug, inspection, problems=problems,
        )

        gaps = [
            {"task": row["key"], "capability_gaps": row["allocation"]["capability_gaps"]}
            for row in normalized if row["allocation"]["capability_gaps"]
        ]
        root_row = next((row for row in normalized if row["key"] == selected_root), None)
        affair_spec = self._plan_spec(
            spec,
            title=str((root_row or {}).get("title") or selected_root or "Complete affair"),
            objective=str((root_row or {}).get("outcome") or ""),
            success_criteria=list((root_row or {}).get("acceptance") or ()),
            problems=problems,
        )
        valid = not problems
        canonical = {
            "schema": "oc.task-plan/4", "project": slug,
            "root_key": selected_root, "inspection": inspection_evidence,
            "advisors": advisor_names, "spec": affair_spec, "tasks": normalized,
            "target_task_id": target_task_id, "expected_revision": expected_revision,
            "prerequisites": sorted(set(prerequisite_ids)),
            "member_revisions": member_revisions,
        }
        digest = (
            hashlib.sha256(json.dumps(
                canonical, ensure_ascii=False, sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")).hexdigest()
            if valid else None
        )
        if target_task_id is not None and digest is not None:
            replay = target.get("plan_pending") == digest or (
                not target.get("plan_pending") and target.get("plan_receipt_ref") == f"work-plan://plan:{digest}"
            )
            if not replay:
                if target["status"] in {"running", "done", "archived"} or (
                        self.task_is_held is not None and self.task_is_held(str(target["id"]))):
                    problems.append({"path": "target_task_id", "message": "release the unfinished affair before splitting"})
                current = {str(member["id"]): str(member["revision"]) for member in members}
                if current != member_revisions or str(target["revision"]) != str(expected_revision):
                    problems.append({"path": "member_revisions", "message": "affair membership or content changed after the reviewed snapshot"})
            if problems:
                valid, digest = False, None
        return {
            **canonical,
            "valid": valid,
            "problems": problems,
            "plan_digest": digest,
            "team": {
                "advisors": advisor_rows,
                "execution_profiles": sorted({
                    str(assignment["profile_ref"]).removeprefix("team/")
                    for row in normalized
                    for assignment in row["allocation"]["assignments"]
                }),
                "hands": sorted({str(row["hand"]) for row in normalized if row["hand"]}),
                "capability_gaps": gaps,
            },
            "summary": {
                "root_key": selected_root,
                "tasks": len(normalized),
                "edges": sum(len(row["depends_on"]) for row in normalized),
                "automatic": sum(row["execution_mode"] == "automatic" for row in normalized),
                "manual": sum(row["execution_mode"] == "manual" for row in normalized),
            },
        }

    def _normalize_allocation(
        self, project: str | None, value: object, *, legacy_assignee: object,
        execution_mode: str, path: str, problems: list[dict],
    ) -> dict:
        """Normalize one Team-aware 0/1/N allocation without physical placement."""

        legacy = str(legacy_assignee or "").strip()
        if value is None and legacy:
            source: object = {
                "state": "assigned",
                "assignments": [{
                    "profile_ref": f"team/{legacy}",
                    "responsibility": "Own this Task.",
                    "participation": "lead",
                }],
                "alternatives": [],
                "rationale": "Normalized from the legacy assignee field.",
                "capability_gaps": [],
            }
        elif value is None:
            source = {
                "state": "unresolved",
                "assignments": [], "alternatives": [],
                "rationale": "No Team Profile has been selected.",
                "capability_gaps": ["No suitable Team Profile has been selected."],
            }
        else:
            source = value
        if not isinstance(source, dict):
            problems.append({"path": path, "message": "must be an object"})
            source = {}
        state = str(source.get("state") or "").strip()
        if state not in {"assigned", "unresolved", "no_team_required"}:
            problems.append({
                "path": f"{path}.state",
                "message": "must be assigned, unresolved, or no_team_required",
            })
        rationale = str(source.get("rationale") or "").strip()
        if not rationale:
            problems.append({"path": f"{path}.rationale", "message": "is required"})
        gaps = self._plan_string_list(
            source.get("capability_gaps", []), f"{path}.capability_gaps", problems,
        )
        raw_assignments = source.get("assignments", [])
        if not isinstance(raw_assignments, list):
            problems.append({"path": f"{path}.assignments", "message": "must be a list"})
            raw_assignments = []
        assignments: list[dict] = []
        seen_profiles: set[str] = set()
        for index, raw in enumerate(raw_assignments):
            item_path = f"{path}.assignments[{index}]"
            if not isinstance(raw, dict):
                problems.append({"path": item_path, "message": "must be an object"})
                continue
            profile_ref = str(raw.get("profile_ref") or raw.get("profile") or "").strip()
            profile = profile_ref.removeprefix("team/")
            participation = str(raw.get("participation") or "").strip()
            responsibility = str(raw.get("responsibility") or "").strip()
            if not profile or "/" in profile:
                problems.append({"path": f"{item_path}.profile_ref", "message": "must be a team/<profile> ref"})
                continue
            if profile in seen_profiles:
                problems.append({"path": item_path, "message": f"duplicate Profile: {profile}"})
                continue
            seen_profiles.add(profile)
            if participation not in {"lead", "contributor", "reviewer"}:
                problems.append({"path": f"{item_path}.participation", "message": "must be lead, contributor, or reviewer"})
            if not responsibility:
                problems.append({"path": f"{item_path}.responsibility", "message": "is required"})
            resolved = None
            try:
                resolved = self._resolve_plan_profile(project, profile)
            except (KeyError, PermissionError, RuntimeError, TypeError, ValueError) as error:
                problems.append({"path": f"{item_path}.profile_ref", "message": str(error)})
            assignment = {
                "profile_ref": f"team/{profile}",
                "responsibility": responsibility,
                "participation": participation,
            }
            if resolved is not None:
                version = resolved.get("graph_version")
                if "graph_version" in raw and (
                    version is None or not same_profile_version(raw["graph_version"], version)
                ):
                    problems.append({
                        "path": f"{item_path}.graph_version",
                        "message": (
                            "unsupported: the Profile has no managed version"
                            if version is None else
                            "upgrade_required: review the current exact Profile version"
                        ),
                    })
                if version is not None:
                    assignment["graph_version"] = version
            assignments.append(assignment)
        alternatives = self._plan_string_list(
            source.get("alternatives", []), f"{path}.alternatives", problems,
        )
        normalized_alternatives: list[str] = []
        for index, raw in enumerate(alternatives):
            profile = raw.removeprefix("team/")
            try:
                self._resolve_plan_profile(project, profile)
            except (KeyError, PermissionError, RuntimeError, TypeError, ValueError) as error:
                problems.append({"path": f"{path}.alternatives[{index}]", "message": str(error)})
            normalized_alternatives.append(f"team/{profile}")
        if state == "assigned" and not assignments:
            problems.append({"path": f"{path}.assignments", "message": "assigned requires at least one Profile"})
        if state != "assigned" and assignments:
            problems.append({"path": f"{path}.assignments", "message": f"{state} requires no assignments"})
        if state == "unresolved" and not gaps:
            problems.append({"path": f"{path}.capability_gaps", "message": "unresolved requires at least one gap"})
        if state == "no_team_required" and gaps:
            problems.append({"path": f"{path}.capability_gaps", "message": "no_team_required cannot declare capability gaps"})
        leads = [row for row in assignments if row["participation"] == "lead"]
        if execution_mode == "automatic" and state == "assigned" and len(leads) != 1:
            problems.append({"path": f"{path}.assignments", "message": "automatic assigned Task requires exactly one lead"})
        if (legacy and leads
            and str(leads[0]["profile_ref"]).removeprefix("team/") != legacy):
            problems.append({"path": path, "message": "allocation lead disagrees with legacy assignee"})
        return {
            "state": state,
            "assignments": assignments,
            "alternatives": normalized_alternatives,
            "rationale": rationale,
            "capability_gaps": gaps,
        }

    def _plan_inspection(self, project: str | None, value: object,
                         *, problems: list[dict]) -> dict:
        source = {} if value is None else value
        if not isinstance(source, dict):
            problems.append({"path": "inspection", "message": "must be an object"})
            source = {}
        candidates = self._plan_string_list(
            source.get("candidate_refs", []), "inspection.candidate_refs", problems,
        )
        inspected = self._plan_string_list(
            source.get("inspected_refs", []), "inspection.inspected_refs", problems,
        )
        if len(candidates) != len(set(candidates)):
            problems.append({"path": "inspection.candidate_refs", "message": "refs must be unique"})
        if len(inspected) != len(set(inspected)):
            problems.append({"path": "inspection.inspected_refs", "message": "refs must be unique"})
        normalized_candidates: list[str] = []
        for index, ref in enumerate(candidates):
            profile = ref.removeprefix("team/")
            if not ref.startswith("team/") or "/" in profile:
                problems.append({"path": f"inspection.candidate_refs[{index}]",
                                 "message": "must identify one team/<profile> Role"})
                continue
            try:
                self._resolve_plan_profile(project, profile)
            except (KeyError, PermissionError, RuntimeError, TypeError, ValueError) as error:
                problems.append({"path": f"inspection.candidate_refs[{index}]", "message": str(error)})
            normalized_candidates.append(f"team/{profile}")
        for index, ref in enumerate(inspected):
            if not any(ref == candidate or ref.startswith(candidate + "/")
                       for candidate in normalized_candidates):
                problems.append({"path": f"inspection.inspected_refs[{index}]",
                                 "message": "must be a candidate Role or one of its descendants"})
        return {
            "schema": "contexture.inspect/1",
            "candidate_refs": normalized_candidates,
            "inspected_refs": inspected,
        }

    def commit_plan(
        self, tasks: list[dict], *, plan_digest: str, root_key: str,
        project: str | None = None, advisors: list[str] | None = None,
        spec: dict | None = None, inspection: dict | None = None,
        target_task_id: str | None = None, expected_revision: str | None = None,
        prerequisites: list[str] | None = None,
        member_revisions: dict[str, str] | None = None,
    ) -> dict:
        if self.change_batch is None:
            return self._commit_plan(
                tasks, plan_digest=plan_digest, root_key=root_key, project=project,
                advisors=advisors, spec=spec, inspection=inspection,
                target_task_id=target_task_id, expected_revision=expected_revision,
                prerequisites=prerequisites,
                member_revisions=member_revisions,
            )
        slug = self._association(project, "create")
        with self.change_batch(
            intent="创建任务计划", scope=[f"projects/{slug}"] if slug else ["work"],
            actor=str(self.actor().principal_id), source="work-plan", authorize_action="read",
        ):
            return self._commit_plan(
                tasks, plan_digest=plan_digest, root_key=root_key, project=project,
                advisors=advisors, spec=spec, inspection=inspection,
                target_task_id=target_task_id, expected_revision=expected_revision,
                prerequisites=prerequisites,
                member_revisions=member_revisions,
            )

    def _commit_plan(
        self, tasks: list[dict], *, plan_digest: str, root_key: str,
        project: str | None = None,
        advisors: list[str] | None = None, spec: dict | None = None,
        inspection: dict | None = None,
        target_task_id: str | None = None, expected_revision: str | None = None,
        prerequisites: list[str] | None = None,
        member_revisions: dict[str, str] | None = None,
    ) -> dict:
        """Commit one validated preview as idempotent Tasks and dependency edges."""
        preview = self.validate_plan(
            tasks, root_key=root_key, project=project, advisors=advisors, spec=spec,
            inspection=inspection,
            target_task_id=target_task_id, expected_revision=expected_revision,
            prerequisites=prerequisites,
            member_revisions=member_revisions,
        )
        if not preview["valid"]:
            details = "; ".join(
                f"{item['path']}: {item['message']}" for item in preview["problems"]
            )
            raise ValueError("plan is invalid: " + details)
        expected = str(plan_digest or "").strip()
        if expected != preview["plan_digest"]:
            raise ValueError("plan_digest does not match the validated plan")
        self._task_context.ensure_storage()  # Fail before creating partial plan state.

        slug = preview["project"]
        receipt_id = f"plan:{expected}"
        receipt_ref = f"work-plan://{receipt_id}"
        by_key = {row["key"]: row for row in preview["tasks"]}
        task_ids: dict[str, str] = {}
        receipts: list[dict] = []
        order = self._plan_order(preview["tasks"])
        root_key = preview["root_key"]
        root_row = by_key[root_key]
        if target_task_id is None:
            root = self.create_task(
                root_row["title"], project=slug, description=root_row["outcome"],
                allocation=root_row["allocation"], execution_mode=root_row["execution_mode"],
                acceptance=root_row["acceptance"], required_capabilities=root_row["required_capabilities"],
                brief=root_row.get("brief"), spec=preview["spec"],
                idempotency_key=f"task-plan:{expected}:{root_key}", plan_receipt_ref=receipt_ref,
                _plan_pending=expected, _publish_materials=False,
            )["task"]
        else:
            root = self._require_task(target_task_id, action="update")
            if root.get("plan_pending") not in {None, expected}:
                raise ValueError("another plan is already being prepared for this affair")
            if not root.get("plan_pending") and root.get("plan_receipt_ref") != receipt_ref:
                root = self.store.update_task(
                    str(root["id"]), title=None, description=None,
                    metadata={"oc_plan_pending": expected, "oc_plan_receipt_ref": receipt_ref},
                    expected_revision=expected_revision,
                )["task"]
                self._committed_task(root, {"ok": True})
                self._task_context.write_managed(
                    str(root["id"]), "spec.md", self._render_spec(slug, root["title"], preview["spec"]),
                )
        task_ids[root_key] = str(root["id"])
        completed_retry = not root.get("plan_pending") and root.get("plan_receipt_ref") == receipt_ref
        if completed_retry:
            existing = {str(row.get("idempotency_key")): row for row in self.store.list_tasks(include_archived=True)}
            for key in order:
                if key != root_key:
                    prior = existing.get(f"task-plan:{expected}:{key}")
                    if prior is None or str(prior.get("affair_root_id")) != str(root["id"]):
                        raise RuntimeError("published plan has missing members; repair before retrying")
                    task_ids[key] = str(prior["id"])
        for key in (value for value in order if value != root_key and not completed_retry):
            row = by_key[key]
            created = self.create_task(
                row["title"], project=slug, description=row["outcome"],
                dependencies=[task_ids[parent] for parent in row["depends_on"]],
                allocation=row["allocation"], execution_mode=row["execution_mode"],
                acceptance=row["acceptance"],
                required_capabilities=row["required_capabilities"],
                brief=row.get("brief"),
                idempotency_key=f"task-plan:{expected}:{key}",
                plan_receipt_ref=receipt_ref,
                affair_root_id=str(root["id"]), _plan_pending=expected,
                _publish_materials=False,
            )
            task = created["task"]
            task_id = str(task["id"])
            task_ids[key] = task_id
            context = created["context"]
            receipts.append({
                "key": key, "task_id": task_id,
                "deduped": bool(created.get("deduped")),
                "assignee": task.get("assignee"),
                "allocation": task.get("allocation"),
                "execution": task.get("execution"),
                "dependencies": list(task.get("dependencies") or []),
                "context_ref": context.get("ref"),
            })

        if not completed_retry:
            for key in order:
                task = self._require_pending_plan_task(task_ids[key], expected)
                edges = dependency_edges(task)
                for parent in by_key[key]["depends_on"]:
                    edges = [edge for edge in edges if edge["depends_on"] != task_ids[parent]]
                    edges.append({"depends_on": task_ids[parent], "scope": "task"})
                if key == root_key:
                    for parent in preview["prerequisites"]:
                        edges = [edge for edge in edges if edge["depends_on"] != parent]
                        edges.append({"depends_on": parent, "scope": "affair"})
                linked = self.store.replace_dependencies(
                    task_ids[key], [edge["depends_on"] for edge in edges],
                    dependency_edges=edges, expected_revision=task["revision"],
                )
                self._committed_task(linked["task"], linked)
            # Members can be complete individually while the Root's pending gate
            # keeps the entire plan non-runnable. Publish the Root last.
            for key in [value for value in reversed(order) if value != root_key] + [root_key]:
                task = self._require_pending_plan_task(task_ids[key], expected)
                self._publish_materials(task, clear_pending=True)
        receipts = [{
            "key": key, "task_id": identity, "deduped": completed_retry,
            "allocation": (task := self._require_task(identity)).get("allocation"),
            "assignee": task.get("assignee"), "execution": task.get("execution"),
            "dependencies": task.get("dependencies"),
            "context_ref": task["context_ref"],
        } for key in order for identity in (task_ids[key],)]
        return {
            "ok": True, "schema": "oc.task-plan-commit/4",
            "project": slug,
            "plan_digest": expected, "tasks": receipts,
            "root_id": task_ids[preview["root_key"]],
            "task_ids": task_ids, "team": preview["team"],
            "receipt": {"ref": receipt_ref},
            "graph": self.task_graph(
                project=self._scope_value(slug), task_id=task_ids[preview["root_key"]],
            ),
        }

    def create_task(
        self, title: str, *, project: str | None = None, description: str = "",
        dependencies: list[str] | None = None, assignee: str | None = None,
        allocation: dict | None = None,
        execution_mode: str = "manual",
        acceptance: list[str] | None = None,
        required_capabilities: list[str] | None = None,
        brief: str | None = None,
        spec: dict | None = None,
        idempotency_key: str | None = None,
        plan_receipt_ref: str | None = None,
        unattended: bool | None = None,
        machine: str | None = None,
        agent: str | None = None,
        affair_root_id: str | None = None,
        _plan_pending: str | None = None,
        _publish_materials: bool = True,
    ) -> dict:
        slug = self._association(project, "create")
        clean_title = str(title or "").strip()
        if not clean_title:
            raise ValueError("title is required")
        deps = list(dict.fromkeys(self._task_id(value) for value in dependencies or ()))
        self._require_dependencies(deps)
        if affair_root_id is not None:
            root = self._require_task(affair_root_id, action="update")
            if root.get("plan_pending") and root["plan_pending"] != _plan_pending:
                raise ValueError("finish the current pending plan before adding execution members")
            if str(root.get("affair_root_id")) != str(root["id"]) or root.get("project") != slug:
                raise ValueError("a member must belong to an affair in the same Project")
            if root["status"] in {"running", "done", "archived"} or (
                    self.task_is_held is not None and self.task_is_held(str(root["id"]))):
                raise ValueError("release the affair before splitting or adding members")
        allocation_problems: list[dict] = []
        normalized_allocation = self._normalize_allocation(
            slug, allocation, legacy_assignee=assignee,
            execution_mode=str(execution_mode).strip().lower(),
            path="allocation", problems=allocation_problems,
        )
        if allocation_problems:
            raise ValueError("; ".join(
                f"{item['path']}: {item['message']}" for item in allocation_problems
            ))
        metadata = self._execution_metadata(
            slug,
            allocation=normalized_allocation, execution_mode=execution_mode,
            idempotency_key=idempotency_key,
            plan_receipt_ref=plan_receipt_ref,
            materials_committed=(str(execution_mode).strip().lower() != "automatic"),
        )
        metadata.update(self._unattended_metadata(
            str(execution_mode).strip().lower(), unattended, machine, agent,
        ))
        if _plan_pending:
            metadata["oc_plan_pending"] = _plan_pending
        context_body = None
        spec_body = None
        if acceptance is not None or required_capabilities is not None or brief is not None:
            problems: list[dict] = []
            criteria = self._plan_string_list(
                acceptance or [], "acceptance", problems, required=True,
            )
            capabilities = self._plan_string_list(
                required_capabilities or [], "required_capabilities", problems,
            )
            if problems:
                raise ValueError("; ".join(
                    f"{item['path']}: {item['message']}" for item in problems
                ))
            context_body = self._plan_brief({
                "title": clean_title,
                "outcome": str(description or "").strip() or clean_title,
                "acceptance": criteria,
                "required_capabilities": capabilities,
                "depends_on": deps,
                **({"brief": str(brief).strip()} if str(brief or "").strip() else {}),
            })
            self._task_context.ensure_storage()
        if spec is not None or (affair_root_id is None and acceptance is not None):
            problems = []
            normalized_spec = self._plan_spec(
                spec, title=clean_title,
                objective=str(description or "").strip() or clean_title,
                success_criteria=list(acceptance or ()), problems=problems,
            )
            if problems:
                raise ValueError("; ".join(
                    f"{item['path']}: {item['message']}" for item in problems
                ))
            spec_body = self._render_spec(slug, clean_title, normalized_spec)
            self._task_context.ensure_storage()
        created = self.store.create_task(
            project=slug, title=clean_title, description=str(description or ""),
            dependencies=deps, metadata=metadata, affair_root_id=affair_root_id,
        )
        try:
            return self._initialize_created_task(
                created, context_body=context_body, spec_body=spec_body,
                publish_materials=_publish_materials, allocation=normalized_allocation,
            )
        except Exception as error:
            if not created.get("deduped"):
                self._committed_task(created["task"], created)
                raise OperationEvidenceError(
                    "Task committed but its requested context/materials did not finish; inspect it before retrying"
                ) from error
            raise

    def _initialize_created_task(self, created, *, context_body, spec_body, publish_materials, allocation):
        if context_body is not None:
            task_id = str(created["task"]["id"])
            existing = None
            if created.get("deduped"):
                try:
                    existing = self._task_context.read_managed(
                        task_id, "brief.md", byte_budget=1,
                    )
                except FileNotFoundError:
                    pass
            if existing is None:
                existing = self._task_context.write_managed(
                    task_id, "brief.md", context_body,
                )
            created["context"] = existing
        if spec_body is not None:
            task_id = str(created["task"]["id"])
            existing_spec = None
            if created.get("deduped"):
                try:
                    existing_spec = self._task_context.read_managed(
                        task_id, "spec.md", byte_budget=1,
                    )
                except FileNotFoundError:
                    pass
            if existing_spec is None:
                existing_spec = self._task_context.write_managed(
                    task_id, "spec.md", spec_body,
                )
            created["spec"] = existing_spec
        execution = created["task"].get("execution") or {}
        if (context_body is not None and publish_materials
                and execution.get("mode") == "automatic"
                and (
                    execution.get("dispatchable")
                    or allocation.get("state") == "no_team_required"
                )
                and not execution.get("materials_committed")):
            # A Root's whole-affair spec is part of its dispatchable material.
            # Publish only after every requested managed document exists.
            created["task"] = self._publish_materials(created["task"])
        self._committed_task(created["task"], created)
        return created

    def upgrade_task_profiles(self, task_id: str, *, expected_revision: str,
                              project: str | None = None) -> dict:
        """C6: the user explicitly moves one Task to the current Profile versions.

        Pins are re-resolved from the current Team authority and applied as one
        reviewed allocation change at the caller's Task revision; nothing else
        about the Task changes. Unchanged Profiles report ``unchanged``.
        """
        selected = self._require_task(task_id, project=project, action="update")
        if selected.get("plan_pending"):
            raise ValueError("finish the pending plan before changing its selected inputs")
        allocation = selected.get("allocation")
        if not isinstance(allocation, dict) or not allocation.get("assignments"):
            raise ValueError("Task has no Profile allocation to upgrade")
        upgraded, changes = deepcopy(allocation), []
        for row in upgraded["assignments"]:
            profile = str(row.get("profile_ref") or "").removeprefix("team/")
            current = self._resolve_plan_profile(
                selected.get("project"), profile,
            ).get("graph_version")
            if current is None:
                raise RuntimeError("unsupported: the Profile has no managed version")
            changed = not same_profile_version(row.get("graph_version"), current)
            changes.append({"profile_ref": row.get("profile_ref"),
                            "status": "upgraded" if changed else "unchanged"})
            row["graph_version"] = current
        if not any(item["status"] == "upgraded" for item in changes):
            return {"ok": True, "task": selected, "profiles": changes}
        updated = self.update_task(str(selected["id"]), allocation=upgraded,
                                   expected_revision=expected_revision)
        return {**updated, "profiles": changes}

    def update_task(
        self, task_id: str, *, project: str | None = None, title: str | None = None,
        description: str | None = None, assignee: str | None = None,
        allocation: dict | None = None,
        execution_mode: str | None = None,
        expected_revision: str | None = None,
        unattended: bool | None = None,
        machine: str | None = None,
        agent: str | None = None,
    ) -> dict:
        selected = self._require_task(task_id, project=project, action="update")
        if selected.get("plan_pending"):
            raise ValueError("finish the exact pending plan before revising this Task")
        slug = selected.get("project")
        if title is not None and not str(title).strip():
            raise ValueError("title must not be empty")
        metadata = {}
        if any(value is not None for value in (
            assignee, allocation, execution_mode,
        )):
            current_mode = str((selected.get("execution") or {}).get("mode") or "manual")
            target_mode = str(execution_mode or current_mode)
            materials_committed = (
                True if target_mode == "manual"
                else bool((selected.get("execution") or {}).get("materials_committed"))
                if current_mode == "automatic"
                else False
            )
            allocation_problems: list[dict] = []
            normalized_allocation = self._normalize_allocation(
                slug,
                (allocation if allocation is not None else
                 None if assignee is not None else selected.get("allocation")),
                legacy_assignee=(assignee if assignee is not None else None),
                execution_mode=target_mode,
                path="allocation", problems=allocation_problems,
            )
            if allocation_problems:
                raise ValueError("; ".join(
                    f"{item['path']}: {item['message']}" for item in allocation_problems
                ))
            self._require_reviewed_upgrade(
                selected, normalized_allocation, allocation, expected_revision,
            )
            metadata = self._execution_metadata(
                slug,
                allocation=normalized_allocation,
                execution_mode=(execution_mode if execution_mode is not None
                                else (selected.get("execution") or {}).get("mode", "manual")),
                materials_committed=materials_committed,
                plan_receipt_ref=selected.get("plan_receipt_ref"),
                idempotency_key=selected.get("idempotency_key"),
            )
        if any(value is not None for value in (execution_mode, unattended, machine, agent)):
            current = selected.get("execution") or {}
            target_mode = str(execution_mode or current.get("mode") or "manual").strip().lower()
            if target_mode != "automatic" and unattended is None and machine is None and agent is None:
                # Switching to manual drops hosting instead of refusing.
                on, where, kind = False, None, None
            else:
                on = bool(current.get("unattended")) if unattended is None else unattended
                where = machine if machine is not None else (current.get("machine") if on else None)
                kind = agent if agent is not None else (current.get("agent") if on else None)
            metadata.update(self._unattended_metadata(target_mode, on, where, kind))
        result = self.store.update_task(
            str(selected["id"]),
            title=str(title).strip() if title is not None else None,
            description=str(description) if description is not None else None,
            metadata=metadata, expected_revision=expected_revision,
        )
        self._committed_task(result["task"], result)
        return result

    def move_task(self, task_id: str, status: str, *, project: str | None = None,
                  expected_revision: str | None = None) -> dict:
        result = self._move_task(task_id, status, project=project,
                                 expected_revision=expected_revision)
        if result["task"].get("status") == "done":
            self._notify_closed(str(result["task"]["id"]))
        return result

    def _notify_closed(self, task_id: str) -> None:
        """An observer: a lease that cannot be ended now ends on its next call."""

        if self.task_closed is None:
            return
        try:
            self.task_closed(task_id)
        except Exception:
            pass

    def _move_task(self, task_id: str, status: str, *, project: str | None = None,
                   expected_revision: str | None = None) -> dict:
        selected = self._require_task(task_id, project=project, action="update")
        target = str(status or "").lower().strip()
        if target == "ready":
            target = "todo"
        if target not in {"todo", "running", "blocked", "done"}:
            raise ValueError("status must be todo, running, blocked, or done")
        if (target == "done"
                and (selected.get("execution") or {}).get("mode") == "automatic"):
            raise PermissionError(
                "an automatic Task is completed by its lease holder through submit-task"
            )
        if target == "done":
            # Completion is an explicit approval action at the Task's scope.
            # Tenant-wide owner/founder status is irrelevant for a Project
            # Task; the Project role decides.
            self._authorize_scope(selected.get("project"), "approve")
        if target in {"running", "done"}:
            self._require_dependencies_done(selected, target)
        result = self.store.move_task(
            str(selected["id"]), status=target, expected_revision=expected_revision,
        )
        self._committed_task(result["task"], result)
        return result

    # ------------------------------------------------ lease state machine
    # The operations below serve only ``WorkLeaseApplication``. They are
    # not part of ``WorkAPI`` and must never be mapped to a Tool or HTTP route:
    # the lease application authenticates the holder before it calls them.
    def authorize_lease_scope(self, project: str | None, *, write: bool = True) -> str | None:
        """Normalize a dispatch scope and require the caller's access to it.

        A scope is one Project, or ``None`` (or ``"none"``) for Tasks without one.
        """

        return self._association(project, "update" if write else "read")

    def authorize_lease_task(self, task_id: str, *, project: str | None = None,
                             write: bool = True) -> dict:
        """One stored Task whose scope the caller may read or write."""

        return self._require_task(task_id, project=project,
                                  action="update" if write else "read")

    def lease_task(self, task_id: str) -> dict | None:
        """One stored Task, or ``None`` once it no longer exists."""

        return self.store.get_task(self._task_id(task_id))

    def lease_tasks(self, project: str | None) -> list[dict]:
        """Active Tasks of one scope with derived ready state, without caller authorization."""

        return self._scoped_tasks((project,))

    def lease_transition(self, task_id: str, status: str, *,
                         expected_revision: str | None = None) -> dict:
        """Move a Task as the lease state machine requires (never to ``done``)."""

        target = "todo" if status == "ready" else str(status)
        if target not in {"todo", "running", "blocked"}:
            raise ValueError("a lease may move a Task to todo, running or blocked only")
        result = self.store.move_task(
            self._task_id(task_id), status=target, expected_revision=expected_revision,
        )
        self._committed_task(result["task"], result)
        return result

    def complete_leased_task(self, task_id: str, *,
                             expected_revision: str | None = None) -> dict:
        """Finish a Task for its lease holder after the server-owned evidence gate.

        An automatic Task has no approving person in the loop, so its published
        findings and acceptance evidence are the whole gate.  A manual Task
        keeps the ordinary completion rule of ``move_task``.
        """

        selected = self._require_task(task_id, action="update")
        decision = self.completion_decision(str(selected["id"]))
        if not decision["allowed"]:
            raise ValueError(
                "Task completion evidence is incomplete: " + ", ".join(decision["missing"])
            )
        if (selected.get("execution") or {}).get("mode") != "automatic":
            # The lease holder completes its own lease; no close notification.
            moved = self._move_task(str(selected["id"]), "done",
                                    expected_revision=expected_revision)
            return {**moved, "completion": decision}
        self._require_dependencies_done(selected)
        moved = self.store.move_task(
            str(selected["id"]), status="done", expected_revision=expected_revision,
        )
        self._committed_task(moved["task"], moved)
        return {**moved, "completion": decision}

    def add_dependency(self, task_id: str, depends_on: str, *,
                       project: str | None = None, dependency_scope: str | None = None,
                       expected_revision: str | None = None) -> dict:
        """Make one Task wait for another visible Task, whatever their Projects."""

        child = self._require_task(task_id, project=project, action="update")
        parent = self._require_task(depends_on)
        if parent.get("status") == "archived":
            raise ValueError("an archived task cannot become a dependency")
        previous = next((edge for edge in dependency_edges(child)
                         if edge["depends_on"] == str(parent["id"])), None)
        if dependency_scope is None and previous is not None and previous["scope"] != "task":
            raise ValueError("scoped_dependency_contract_required: read and explicitly preserve the prerequisite scope")
        dependency_scope = dependency_scope or "task"
        if dependency_scope not in {"task", "affair"}:
            raise ValueError("dependency_scope must be task or affair")
        self._require_editable_dependencies(child)
        edges = [edge for edge in dependency_edges(child) if edge["depends_on"] != str(parent["id"])]
        edges.append({"depends_on": str(parent["id"]), "scope": dependency_scope})
        dependencies = [edge["depends_on"] for edge in edges]
        current = self.store.list_tasks(include_archived=True)
        changed = [
            {**task, "dependencies": dependencies, "dependency_edges": edges}
            if str(task.get("id")) == str(child.get("id")) else task
            for task in current
        ]
        if problem := membership_problem(changed) or cycle_problem(changed):
            raise ValueError(problem)
        result = self.store.replace_dependencies(
            str(child["id"]), dependencies, dependency_edges=edges,
            expected_revision=expected_revision or str(child["revision"]),
        )
        self._committed_task(result["task"], result)
        return result

    def remove_dependency(self, task_id: str, depends_on: str, *,
                          project: str | None = None,
                          expected_revision: str | None = None) -> dict:
        child = self._require_task(task_id, project=project, action="update")
        self._require_editable_dependencies(child)
        dependency = self._task_id(depends_on)
        if expected_revision is None and any(edge["depends_on"] == dependency and edge["scope"] == "affair"
                                              for edge in dependency_edges(child)):
            raise ValueError("scoped_dependency_contract_required: read the affair and submit its revision")
        edges = [edge for edge in dependency_edges(child) if edge["depends_on"] != dependency]
        result = self.store.replace_dependencies(
            str(child["id"]), [edge["depends_on"] for edge in edges],
            dependency_edges=edges, expected_revision=expected_revision or str(child["revision"]),
        )
        self._committed_task(result["task"], result)
        return result

    def archive_task(self, task_id: str, *, project: str | None = None) -> dict:
        selected = self._require_task(task_id, project=project, action="delete")
        if selected.get("plan_pending"):
            raise ValueError("finish or explicitly repair the pending plan before archiving")
        if str(selected.get("affair_root_id")) != str(selected["id"]):
            raise ValueError("archive the whole affair, not an execution member independently")
        members = [task for task in self.store.list_tasks()
                   if str(task.get("affair_root_id")) == str(selected["id"])]
        if len(members) > 1:
            result = self.store.archive_affair(str(selected["id"]), expected_revision=selected["revision"])
            for member in members:
                self._notify_closed(str(member["id"]))
            self._committed_task(selected, result)
            return result
        dependants = [
            task["id"] for task in self.store.list_tasks()
            if selected["id"] in task.get("dependencies", [])
        ]
        if dependants:
            raise ValueError("task is still required by: " + ", ".join(dependants))
        result = self.store.archive_task(str(selected["id"]))
        self._committed_task(selected, result)
        self._notify_closed(str(selected["id"]))
        return result

    def add_comment(self, task_id: str, body: str, *, project: str | None = None) -> dict:
        selected = self._require_task(task_id, project=project, action="create")
        text = str(body or "").strip()
        if not text:
            raise ValueError("comment body is required")
        author = str(self.actor().principal_id)
        via = self._comment_via()
        # work_task_comment is a durable table: the source rides in the existing
        # author column ("<principal>\x1f<agent>") instead of a new column.
        result = self.store.add_comment(
            str(selected["id"]), text, f"{author}{_VIA}{via}" if via else author,
        )
        self._committed_task(selected, result)
        return result

    def _comment_via(self) -> str:
        """The Agent connection a comment came through; empty when the person wrote it."""
        facts = dict(self.credential() or {}) if self.credential is not None else {}
        if str(facts.get("kind") or "") not in {"hand", "oauth_mcp"}:
            return ""
        label = str(facts.get("label") or facts.get("client_id") or "").strip()
        return "".join(char for char in label if char.isprintable() and char != _VIA)[:120]

    def list_comments(self, task_id: str, *, project: str | None = None) -> dict:
        selected = self._require_task(task_id, project=project)
        comments = []
        for row in self.store.list_comments(str(selected["id"])):
            author, _, via = str(row.get("author") or "").partition(_VIA)
            comments.append({**row, "author": author, "via": via or None})
        return {"project": selected.get("project"), "task_id": str(selected["id"]),
                "count": len(comments), "comments": comments}

    def list_context(self, subject_ref: str, *, path: str = "", limit: int = 200) -> dict:
        return self._task_context.list(subject_ref, path=path, limit=limit)

    def read_context(self, subject_ref: str, *, ref: str,
                     byte_budget: int = 262_144) -> dict:
        return self._task_context.read(
            subject_ref, ref=ref, byte_budget=byte_budget,
        )

    def write_context(self, subject_ref: str, *, ref: str, body: str,
                      expected_etag: str | None = None) -> dict:
        return self._task_context.write(
            subject_ref, ref=ref, body=body, expected_etag=expected_etag,
        )

    def append_context(self, subject_ref: str, *, destination: str, body: str,
                       title: str | None = None, expected_etag: str | None = None) -> dict:
        return self._task_context.append(
            subject_ref, destination=destination, body=body, title=title,
            expected_etag=expected_etag,
        )

    def prepare_context(self, task_id: str) -> dict:
        return self._task_context.prepare(task_id)

    def completion_decision(self, task_id: str, outcome: str = "succeeded") -> dict:
        """Evaluate the server-owned Task completion gate without moving state."""

        return self._task_context.completion(task_id, outcome=outcome)

    def context_view(self, task_id: str, *, project: str | None = None,
                     byte_budget: int = 262_144) -> dict:
        return self._task_context.view(
            self.get_task(task_id, project=project), byte_budget=byte_budget,
        )

    def _plan_spec(self, value: object, *, title: str, objective: str,
                   success_criteria: list[str], problems: list[dict]) -> dict:
        source = {} if value is None else value
        if not isinstance(source, dict):
            problems.append({"path": "spec", "message": "must be an object"})
            source = {}
        allowed = {
            "objective", "desired_outcomes", "success_criteria", "in_scope",
            "out_of_scope", "constraints", "assumptions", "source_refs",
        }
        unknown = sorted(set(source) - allowed)
        if unknown:
            problems.append({
                "path": "spec", "message": "unknown keys: " + ", ".join(unknown),
            })
        selected_objective = str(source.get("objective") or objective or title).strip()
        if not selected_objective:
            problems.append({"path": "spec.objective", "message": "is required"})
        result = {"objective": selected_objective}
        defaults = {
            "desired_outcomes": [objective or title],
            "success_criteria": success_criteria,
            "in_scope": [], "out_of_scope": [], "constraints": [],
            "assumptions": [], "source_refs": [],
        }
        for name, fallback in defaults.items():
            result[name] = self._plan_string_list(
                source.get(name, fallback), f"spec.{name}", problems,
                required=name == "success_criteria",
            )
        return result

    @staticmethod
    def _render_spec(project: str | None, title: str, spec: dict) -> str:
        lines = [
            "# Affair specification", "",
            "> Managed by OC as the Root Task's whole-affair contract.", "",
            f"Project: project://{project}" if project else "Project: none",
            f"Title: {title}", "",
            "## Objective", "", str(spec["objective"]),
        ]
        for heading, key in (
            ("Desired outcomes", "desired_outcomes"),
            ("Success criteria", "success_criteria"),
            ("In scope", "in_scope"),
            ("Out of scope", "out_of_scope"),
            ("Constraints", "constraints"),
            ("Assumptions", "assumptions"),
            ("Source refs", "source_refs"),
        ):
            lines.extend(("", f"## {heading}", ""))
            values = list(spec.get(key) or ())
            lines.extend(f"- {item}" for item in values)
            if not values:
                lines.append("- None declared.")
        return "\n".join(lines).rstrip() + "\n"

    @staticmethod
    def _plan_string_list(value: object, path: str, problems: list[dict], *,
                          required: bool = False) -> list[str]:
        if not isinstance(value, list):
            problems.append({"path": path, "message": "must be a list of strings"})
            return []
        rows: list[str] = []
        for index, item in enumerate(value):
            if not isinstance(item, str):
                problems.append({
                    "path": f"{path}[{index}]", "message": "must be a string",
                })
                continue
            text = str(item or "").strip()
            if not text:
                problems.append({"path": f"{path}[{index}]", "message": "must not be empty"})
            else:
                rows.append(text)
        if required and not rows:
            problems.append({"path": path, "message": "at least one acceptance criterion is required"})
        return rows

    def _resolve_plan_profile(self, project: str | None, name: str) -> dict:
        if self.team is None or not callable(getattr(self.team, "resolve_assignment", None)):
            raise RuntimeError("Team assignment resolver is unavailable")
        assignment = self.team.resolve_assignment(project, name)
        profile = assignment.get("profile") if isinstance(assignment, dict) else None
        if not isinstance(profile, dict) or not str(profile.get("hand") or ""):
            raise RuntimeError("Team assignment resolver returned no Hand")
        result: dict[str, Any] = {
            "name": str(profile.get("name") or name),
            "hand": str(profile["hand"]),
            "division": str(profile.get("division") or ""),
            "description": str(profile.get("description") or ""),
        }
        if "graph_version" in profile:
            result["graph_version"] = ProfileGraphVersion.from_dict(
                profile["graph_version"],
            ).to_dict()
        return result

    def _revalidate_allocation_versions(self, project: str | None,
                                        allocation: object) -> None:
        if not isinstance(allocation, dict):
            return
        for row in allocation.get("assignments", []):
            if not isinstance(row, dict):
                raise TypeError("invalid allocation assignment metadata")
            pinned = row.get("graph_version")
            if "graph_version" in row:
                ProfileGraphVersion.from_dict(pinned)
            if self.team is None:
                if "graph_version" in row:
                    raise RuntimeError("unsupported: managed Team resolver is unavailable")
                continue
            profile = str(row.get("profile_ref") or "").removeprefix("team/")
            current = self._resolve_plan_profile(project, profile).get("graph_version")
            # Decision 3: a pinned Task keeps its version across unrelated
            # releases; only a change to this Profile needs an explicit upgrade.
            if not same_profile_version(pinned, current):
                raise RuntimeError(
                    "upgrade_required: approved Profile version changed; "
                    "review a new exact allocation and create a new Attempt"
                )

    @staticmethod
    def _require_reviewed_upgrade(
        selected: dict, normalized: dict, supplied: dict | None, revision: str | None,
    ) -> None:
        old_versions = [
            row.get("graph_version")
            for row in (selected.get("allocation") or {}).get("assignments", [])
        ]
        new_versions = [row.get("graph_version") for row in normalized["assignments"]]
        if old_versions == new_versions or not any(
            version is not None for version in [*old_versions, *new_versions]
        ):
            return
        if (supplied is None or revision is None
                or str(revision) != str(selected.get("revision"))):
            raise ValueError(
                "upgrade_required: an explicit reviewed allocation and current "
                "Task revision are required"
            )
        supplied_by_ref = {
            row.get("profile_ref"): row for row in supplied.get("assignments", [])
        }
        for row in normalized["assignments"]:
            if row.get("graph_version") is not None and (
                supplied_by_ref.get(row["profile_ref"], {}).get("graph_version")
                != row["graph_version"]
            ):
                raise ValueError(
                    "upgrade_required: review the exact new allocation version"
                )

    @staticmethod
    def _plan_cycle(tasks: list[dict]) -> list[str] | None:
        dependencies = {row["key"]: list(row["depends_on"]) for row in tasks}
        visiting: list[str] = []
        visited: set[str] = set()

        def visit(key: str) -> list[str] | None:
            if key in visiting:
                start = visiting.index(key)
                return [*visiting[start:], key]
            if key in visited:
                return None
            visiting.append(key)
            for parent in dependencies.get(key, []):
                if parent in dependencies:
                    found = visit(parent)
                    if found:
                        return found
            visiting.pop()
            visited.add(key)
            return None

        for key in dependencies:
            found = visit(key)
            if found:
                return found
        return None

    @staticmethod
    def _plan_order(tasks: list[dict]) -> list[str]:
        """Stable topological order; validation guarantees the graph is acyclic."""
        remaining = {row["key"]: set(row["depends_on"]) for row in tasks}
        declared = [row["key"] for row in tasks]
        ordered: list[str] = []
        while remaining:
            ready = [key for key in declared if key in remaining and not remaining[key]]
            if not ready:
                raise RuntimeError("validated plan unexpectedly contains a dependency cycle")
            for key in ready:
                ordered.append(key)
                remaining.pop(key)
                for parents in remaining.values():
                    parents.discard(key)
        return ordered

    @staticmethod
    def _plan_brief(task: dict) -> str:
        acceptance = "\n".join(f"- {item}" for item in task["acceptance"])
        capabilities = (
            "\n".join(f"- {item}" for item in task["required_capabilities"])
            or "- None declared"
        )
        dependencies = (
            "\n".join(f"- {item}" for item in task["depends_on"])
            or "- None"
        )
        extra = f"\n\n## Working notes\n\n{task['brief']}" if task.get("brief") else ""
        return (
            f"# {task['title']}\n\n"
            f"## Outcome\n\n{task['outcome']}\n\n"
            f"## Acceptance\n\n{acceptance}\n\n"
            f"## Required capabilities\n\n{capabilities}\n\n"
            f"## Depends on Tasks\n\n{dependencies}"
            f"{extra}\n"
        )

    def _project(self, project: str, *, action: str = "read") -> str:
        slug = str(project or "").removeprefix("project://").strip()
        if not slug or "/" in slug or len(slug) > 128 or slug == NO_PROJECT:
            raise ValueError("project must be a project slug or project:// ref")
        if self.project_lookup is not None:
            self.project_lookup(slug)
        self._authorize_scope(slug, action)
        return slug

    def _association(self, project: str | None, action: str) -> str | None:
        """The Project a new Task or plan joins; ``None`` or ``"none"`` means none."""

        if project is None or str(project).strip() in {"", NO_PROJECT}:
            self._authorize_scope(None, action)
            return None
        return self._project(project, action=action)

    def _authorize_scope(self, project: str | None, action: str) -> None:
        if self.access_authorize is not None:
            self.access_authorize(project, action)

    def _can_read_unassigned(self) -> bool:
        try:
            self._authorize_scope(None, "read")
        except PermissionError:
            return False
        return True

    @staticmethod
    def _scope_value(project: str | None) -> str:
        """The listing filter selecting exactly one scope."""

        return NO_PROJECT if project is None else project

    @staticmethod
    def _label(project: str | None) -> str | None:
        """Echo a listing filter: a slug, ``"none"``, or ``None`` for every scope."""

        value = str(project or "").removeprefix("project://").strip()
        return value or None

    def _scopes(self, project: str | None) -> tuple[str | None, ...]:
        """The scopes a listing covers, each readable by the caller.

        Without a filter: every visible Project plus, when the tenant may be
        read, the Tasks without a Project.
        """

        if project is not None and str(project).strip():
            return (self._association(project, "read"),)
        actor = self.actor()
        declared = tuple(self.project_slugs() if self.project_slugs else actor.allowed_projects)
        visible = tuple(sorted({slug for slug in declared if slug in actor.allowed_projects}))
        return (*visible, None) if self._can_read_unassigned() else visible

    @staticmethod
    def _matches(actual: str | None, project: str | None) -> bool:
        """Whether a Task's Project satisfies an optional ``project`` argument."""

        if project is None or not str(project).strip():
            return True
        value = str(project).removeprefix("project://").strip()
        return actual is None if value == NO_PROJECT else actual == value

    @staticmethod
    def _task_id(value: object) -> str:
        task_id = str(value or "").strip()
        if not task_id or not task_id.isdigit():
            raise ValueError("task_id must be an integer Task id")
        return task_id

    def _require_task(self, task_id: str, *, project: str | None = None,
                      action: str = "read", _pending_plan_digest: str | None = None) -> dict:
        """One stored Task, authorized at its own scope for *action*.

        A named scope is authorized before the Task is read, so a caller
        without access learns nothing about the Task.
        """

        named = project is not None and bool(str(project).strip())
        if named:
            self._association(project, action)
        selected = self.store.get_task(self._task_id(task_id))
        if selected is None or not self._matches(selected.get("project"), project):
            raise KeyError(task_id)
        if not named:
            self._association(selected.get("project"), action)
        if action != "read" and selected.get("affair_root_id") is None:
            raise WorkBoundaryMigrationRequired()
        if action != "read" and str(selected.get("affair_root_id")) != str(selected["id"]):
            root = self.store.get_task(str(selected["affair_root_id"]))
            if (action in {"update", "delete"} and root is not None and root.get("plan_pending")
                    and root["plan_pending"] != _pending_plan_digest):
                raise ValueError("finish the exact pending plan before mutating its execution members")
            if root is not None and root["status"] in {"running", "done", "archived"}:
                raise ValueError("the affair's final integration has started; do not mutate its completed members")
        return selected

    def _require_pending_plan_task(self, task_id: str, plan_digest: str) -> dict:
        """Return only a Task owned by this exact unpublished plan.

        ``commit_plan`` has already authorized the Project-level create (or an
        existing Root update) before it creates any state.  Its internal DAG
        linking and material publication are part of that one atomic command,
        not a second user-requested Task update.  The pending digest is the
        capability fence that prevents this narrow path from touching an
        unrelated or already published Task.
        """

        selected = self._require_task(task_id)
        if selected.get("plan_pending") != plan_digest:
            raise ValueError("Task is not owned by this exact pending plan")
        return selected

    def _require_dependencies(self, identifiers: list[str]) -> None:
        """New dependencies must be active Tasks the caller can see."""

        missing = []
        for value in identifiers:
            try:
                dependency = self._require_task(value)
            except KeyError:
                missing.append(value)
                continue
            if dependency.get("status") == "archived":
                missing.append(value)
        if missing:
            raise ValueError("unknown active dependency: " + ", ".join(missing))

    def _require_dependencies_done(self, selected: dict, target: str = "done") -> None:
        """Start or finish a Task: every dependency is done, and it is not done already.

        A blocked Task may be finished (or restarted) directly once its
        dependencies are done; the two refusals say which reason applies.
        """

        all_tasks = self.store.list_tasks()
        tasks = {str(row["id"]): row for row in all_tasks}
        current = tasks.get(str(selected["id"]), selected)
        root = tasks.get(str(current.get("affair_root_id"))) or current
        if current.get("plan_pending") or root.get("plan_pending"):
            raise ValueError("plan_materials_pending: retry the exact committed preview")
        if root.get("affair_control"):
            raise ValueError("affair is paused or stopped")
        pending = [
            dependency for dependency in effective_dependencies(all_tasks).get(str(current["id"]), ())
            if (tasks.get(str(dependency)) or {}).get("status") != "done"
        ]
        if pending:
            raise ValueError("task dependencies are not complete: " + ", ".join(map(str, pending)))
        if str(current["id"]) == str(current.get("affair_root_id")):
            unfinished = [str(task["id"]) for task in all_tasks
                          if str(task.get("affair_root_id")) == str(current["id"])
                          and str(task["id"]) != str(current["id"]) and task["status"] != "done"]
            if unfinished:
                raise ValueError("affair members are not complete: " + ", ".join(unfinished))
        if current.get("status") not in {"todo", "running", "blocked"}:
            raise ValueError(
                f"a {current.get('status')} Task cannot move to {target} directly"
            )

    @staticmethod
    def _unattended_metadata(mode: str, unattended: object, machine: object,
                             agent: object) -> dict:
        """A hosting computer runs an automatic Task unattended; manual Tasks never do."""

        if unattended is not None and not isinstance(unattended, bool):
            raise ValueError("unattended must be true or false")
        on = bool(unattended)
        where, kind = machine_value(machine), agent_value(agent)
        if mode != "automatic" and on:
            raise ValueError("hosting requires an automatic Task")
        if not on and (where or kind):
            raise ValueError("a machine or Agent can only be chosen for a hosted Task")
        return {"oc_unattended": "1" if on else "", "oc_machine": where, "oc_agent": kind}

    def _execution_metadata(self, project: str | None, **values: object) -> dict:
        mode = str(values.get("execution_mode") or "manual").strip().lower()
        if mode not in {"manual", "automatic"}:
            raise ValueError("execution_mode must be manual or automatic")
        allocation = values.get("allocation")
        if not isinstance(allocation, dict):
            problems: list[dict] = []
            allocation = self._normalize_allocation(
                project, None, legacy_assignee=values.get("assignee"),
                execution_mode=mode, path="allocation", problems=problems,
            )
            if problems:
                raise ValueError("; ".join(item["message"] for item in problems))
        self._revalidate_allocation_versions(project, allocation)
        lead = next((row for row in allocation.get("assignments", [])
                     if row.get("participation") == "lead"), None)
        assignee = (
            str((lead or {}).get("profile_ref") or "").removeprefix("team/")
            if mode == "automatic" else ""
        )
        hand = (
            str(self._resolve_plan_profile(project, assignee)["hand"])
            if assignee and mode == "automatic" else ""
        )
        allocation_json = json.dumps(
            allocation, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        )
        if len(allocation_json.encode("utf-8")) > 16_384:
            raise ValueError("allocation metadata must be at most 16384 UTF-8 bytes")
        allocation_digest = hashlib.sha256(allocation_json.encode("utf-8")).hexdigest()
        dispatchable = self._allocation_dispatchable(allocation, mode)
        return {
            "oc_assignee": assignee,
            "oc_execution_mode": mode,
            "oc_hand": hand,
                "oc_allocation_json": allocation_json,
                "oc_allocation_digest": allocation_digest,
                "oc_dispatchable": "1" if dispatchable else "0",
                **({"oc_plan_receipt_ref": str(values["plan_receipt_ref"])}
                    if values.get("plan_receipt_ref") else {}),
            "oc_materials_committed": (
                "1" if bool(values.get("materials_committed")) else "0"
            ),
            **({"oc_idempotency_key": str(values["idempotency_key"])}
               if values.get("idempotency_key") else {}),
        }

    @staticmethod
    def _with_ready(tasks: list[dict]) -> list[dict]:
        rows = [dict(task) for task in tasks]
        ready = ready_ids(rows)
        roots = {str(row["id"]): row for row in rows}
        for task in rows:
            root = roots.get(str(task.get("affair_root_id"))) or task
            task["plan_pending"] = task.get("plan_pending") or root.get("plan_pending")
            task["affair_control"] = root.get("affair_control")
            if str(task.get("id")) in ready and not task["plan_pending"] and not task["affair_control"]:
                task["status"] = "ready"
        return rows

    def _annotated(self, *, include_archived: bool = False) -> list[dict]:
        """Every Task with derived ready state and DAG membership.

        Dependencies may cross Projects, so both are derived over all Tasks.
        """

        return annotate_dag_membership(self._with_ready(self.store.list_tasks(
            include_archived=include_archived,
        )))

    def _scoped_tasks(self, scopes: tuple[str | None, ...], *,
                      include_archived: bool = False) -> list[dict]:
        return [task for task in self._annotated(include_archived=include_archived)
                if task.get("project") in scopes]

    def _board_tasks(self) -> list[dict]:
        """Coalesce the five concurrent column reads into one Provider read.

        This is a short-lived read-through optimization, not an authority: every
        mutation clears it and the next window re-derives membership from
        Task links.
        """
        now = monotonic()
        with self._board_cache_lock:
            cached = self._board_cache
            if cached is not None and now - cached[0] < 15:
                return [dict(task) for task in cached[1]]
            tasks = self._annotated()
            self._board_cache = (monotonic(), tasks)
            return [dict(task) for task in tasks]

    def _invalidate_board_cache(self) -> None:
        with self._board_cache_lock:
            self._board_cache = None

    def _publish_materials(self, task: dict, *, clear_pending: bool = False) -> dict:
        execution = task.get("execution") or {}
        metadata = self._execution_metadata(
            task.get("project"),
            allocation=task.get("allocation"),
            execution_mode=execution.get("mode", "manual"),
            materials_committed=True,
            plan_receipt_ref=task.get("plan_receipt_ref"),
            idempotency_key=task.get("idempotency_key"),
        )
        if clear_pending:
            metadata["oc_plan_pending"] = ""
        published = self.store.update_task(
            str(task["id"]), title=None, description=None,
            metadata=metadata,
            expected_revision=str(task.get("revision") or ""),
        )
        self._committed_task(published["task"], published)
        return published["task"]

    def _committed_task(self, task: dict, outcome: dict) -> None:
        self._invalidate_board_cache()
        # ``origin`` marks a change to the Task itself, as opposed to its lease;
        # the rest lets a hosting computer's wake filter match without reading.
        execution = task.get("execution") if isinstance(task.get("execution"), dict) else {}
        emit_change(self.changes, "work", str(task["id"]), outcome=outcome, scope={
            "origin": "task", "project": str(task.get("project") or ""),
            "unattended": execution.get("unattended") is True,
            "machine": str(execution.get("machine") or ""),
        })

    def _record_native_task(self, before: dict | None, after: dict) -> None:
        if self.record_change is None:
            return
        try:
            if before is not None and (
                str(before["id"]), before.get("project")
            ) != (str(after["id"]), after.get("project")):
                raise OperationEvidenceError(
                    "Task owner identity/Project invariant violated; historical projection is unavailable"
                )
            left, right = task_projection(before), task_projection(after)
            if left == right:
                return
            record_owner_change(
                self.record_change, actor=str(self.actor().principal_id),
                path=f"work/{after['id']}/task.json", resource_ref=task_ref(str(after["id"])),
                before=left, after=right,
                before_version={"revision": str(before.get("revision") or "")} if before else None,
                after_version={"revision": str(after.get("revision") or "")},
                idempotency_key=f"task:{after['id']}:{after.get('revision')}",
                intent=f"{'新建' if before is None else '更新'}任务「{after.get('title') or after['id']}」",
                parent_path=f"projects/{after['project']}" if after.get("project") else None,
            )
        except Exception as error:
            # SQL already committed. Keep the original invalidation semantics
            # even though the application call now reports incomplete evidence.
            self._committed_task(after, {"ok": True})
            if isinstance(error, OperationEvidenceError):
                raise
            raise OperationEvidenceError("Task committed but its metadata history is incomplete") from error

    def _native_mutation_scope(self, *, task_id: str | None, project: str | None):
        def parent():
            selected = self.store.get_task(str(task_id)) if task_id is not None else None
            slug = selected.get("project") if selected is not None else project
            return f"projects/{slug}" if slug else None
        path = (f"work/{task_id}/task.json" if task_id is not None
                else f"projects/{project}" if project else "work")
        return owner_mutation_scope(actor=lambda: str(self.actor().principal_id), path=path, parent_path=parent)

    @staticmethod
    def _allocation_dispatchable(allocation: dict, execution_mode: str) -> bool:
        if str(execution_mode).strip().lower() != "automatic":
            return True
        return allocation.get("state") == "assigned" and sum(
            row.get("participation") == "lead"
            for row in allocation.get("assignments", [])
        ) == 1


__all__ = ["NO_PROJECT", "WorkActor", "WorkApplication"]
