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
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from re import fullmatch
from threading import Lock
from time import monotonic
from typing import Any

from oc_app.kernel.references import task_ref
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher
from oc_app.modules.team.api.types import ProfileGraphVersion, same_profile_version

from ..domain import (
    annotate_dag_membership,
    cycle_problem,
    graph_projection,
    ready_ids,
    task_family,
)
from ..policies.task_lease import agent_value, machine_value
from ..policies import (
    task_execution_descriptor,
)
from .ports import WorkStore
from .receipts import PlanReceiptRepository, evidence_id
from .task_context import TaskContextApplication

#: The ``project`` value that selects Tasks without a Project.
NO_PROJECT = "none"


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
    plan_receipts: PlanReceiptRepository | None = None
    clock: Callable[[], str] | None = None
    #: ``(project, action)``; ``project`` is ``None`` for tenant-scoped Tasks.
    access_authorize: Callable[[str | None, str], None] | None = None
    changes: ChangePublisher | None = None
    _board_cache: tuple[float, list[dict]] | None = field(
        default=None, init=False, repr=False,
    )
    _board_cache_lock: Any = field(default_factory=Lock, init=False, repr=False)
    _task_context: TaskContextApplication = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._task_context = TaskContextApplication(
            storage=self.context_storage,
            get_task=lambda task_id: self.get_task(task_id),
            require_task=self._require_task,
            normalize_task_id=self._task_id,
            changes=self.changes,
        )

    def list_tasks(self, *, project: str | None = None, include_archived: bool = False,
                   limit: int = 500) -> dict:
        scopes = self._scopes(project)
        bounded = max(1, min(int(limit), 1000))
        tasks = self._scoped_tasks(scopes, include_archived=include_archived)
        return {
            "project": self._label(project),
            "count": min(len(tasks), bounded), "tasks": tasks[:bounded],
            "truncated": len(tasks) > bounded,
        }

    def get_task(self, task_id: str, *, project: str | None = None) -> dict:
        selected = self._require_task(task_id, project=project)
        # Archived downstream links must not change the DAG identity of a live Task.
        # Archived Tasks still get a coherent historical projection when opened directly.
        tasks = self._annotated(include_archived=selected.get("status") == "archived")
        return next(
            task for task in tasks
            if str(task.get("id")) == str(selected.get("id"))
        )

    def task_execution(self, task_id: str, *, project: str | None = None) -> dict:
        """Return the canonical Agent execution and publication refs for one Task."""

        task = self.get_task(task_id, project=project)
        self._revalidate_allocation_versions(task.get("project"), task.get("allocation"))
        return task_execution_descriptor(task)

    def ready_tasks(self, *, project: str | None = None, limit: int = 200) -> dict:
        scopes = self._scopes(project)
        bounded = max(1, min(int(limit), 500))
        tasks = self._scoped_tasks(scopes)
        rows = [
            task for task in tasks
            if task.get("status") == "ready"
            and (
                (task.get("execution") or {}).get("mode") != "automatic"
                or (
                    (task.get("execution") or {}).get("materials_committed") is True
                    and (
                        (task.get("execution") or {}).get("dispatchable") is True
                        or (task.get("allocation") or {}).get("state")
                        == "no_team_required"
                    )
                )
            )
        ]
        return {"project": self._label(project),
                "count": min(len(rows), bounded), "tasks": rows[:bounded],
                "truncated": len(rows) > bounded}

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
            if task.get("status") != selected_status:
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

    def task_records(self, *, project: str | None = None, query: str = "",
                     cursor: str | None = None, limit: int = 30) -> dict:
        """Page Root Tasks, including archived affairs, for Task Context browsing.

        OC Work remains the lifecycle authority. This projection only helps a
        person find a Task's Markdown context.
        """
        scopes = self._scopes(project)
        needle = str(query or "").strip().casefold()
        rows: list[dict] = []
        for task in self._scoped_tasks(scopes, include_archived=True):
            if (task.get("dag") or {}).get("role") != "root":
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
            "schema_version": "oc.task-record-page/1",
            "project": self._label(project), "query": query,
            "count": len(page), "total": len(rows), "tasks": page,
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
        if self.planning_context_reader is not None and slug is not None:
            result["context_closure"] = self.planning_context_reader(
                slug, context_byte_budget,
            )
        return result

    def plan_receipt(self, plan_digest: str, *, project: str | None = None) -> dict:
        if self.plan_receipts is None:
            raise RuntimeError("Work planning receipt storage is unavailable")
        receipt = self.plan_receipts.get_commit(str(plan_digest or "").strip())
        if receipt is None or not self._matches(receipt.get("project"), project):
            raise KeyError(plan_digest)
        self._authorize_scope(receipt.get("project"), "read")
        return receipt

    def task_change_evidence(self, task_id: str, *, project: str | None = None,
                             limit: int = 200) -> dict:
        selected = self._require_task(task_id, project=project)
        if self.plan_receipts is None:
            raise RuntimeError("Work planning receipt storage is unavailable")
        rows = self.plan_receipts.list_changes(str(selected["id"]), limit=limit)
        return {"project": selected.get("project"), "task_id": str(selected["id"]),
                "count": len(rows), "events": rows}

    def validate_plan(
        self, tasks: list[dict], *, root_key: str, project: str | None = None,
        advisors: list[str] | None = None, spec: dict | None = None,
        inspection: dict | None = None,
    ) -> dict:
        """Validate a complete affair whose final acceptance Task is ``root_key``."""
        slug = self._association(project, "read")
        problems: list[dict] = []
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
                "requires_default_execution": bool(
                    mode == "automatic"
                    and allocation["state"] == "no_team_required"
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
            "schema": "oc.task-plan/3", "project": slug,
            "root_key": selected_root, "inspection": inspection_evidence,
            "advisors": advisor_names, "spec": affair_spec, "tasks": normalized,
        }
        digest = (
            hashlib.sha256(json.dumps(
                canonical, ensure_ascii=False, sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")).hexdigest()
            if valid else None
        )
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
        project: str | None = None,
        advisors: list[str] | None = None, spec: dict | None = None,
        inspection: dict | None = None,
    ) -> dict:
        """Commit one validated preview as idempotent Tasks and dependency edges."""
        preview = self.validate_plan(
            tasks, root_key=root_key, project=project, advisors=advisors, spec=spec,
            inspection=inspection,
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
        # The digest covers the Project, so it alone identifies the plan.
        receipt_id = f"plan:{expected}"
        receipt_ref = f"work-plan://{receipt_id}"
        by_key = {row["key"]: row for row in preview["tasks"]}
        task_ids: dict[str, str] = {}
        receipts: list[dict] = []
        order = self._plan_order(preview["tasks"])
        for key in order:
            row = by_key[key]
            created = self.create_task(
                row["title"], project=slug, description=row["outcome"],
                dependencies=[task_ids[parent] for parent in row["depends_on"]],
                allocation=row["allocation"], execution_mode=row["execution_mode"],
                acceptance=row["acceptance"],
                required_capabilities=row["required_capabilities"],
                brief=row.get("brief"),
                spec=preview["spec"] if key == preview["root_key"] else None,
                idempotency_key=f"task-plan:{expected}:{key}",
                plan_receipt_ref=receipt_ref,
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

        # Task creation is one transaction per Task. Build the complete native DAG
        # and every brief first, then publish automatic Tasks from the Root
        # backwards. Sources become dispatchable only after the batch exists.
        receipts_by_key = {row["key"]: row for row in receipts}
        for key in reversed(order):
            receipt = receipts_by_key[key]
            task = self.get_task(receipt["task_id"])
            if ((task.get("execution") or {}).get("mode") == "automatic"
                    and (
                        (task.get("execution") or {}).get("dispatchable")
                        or (task.get("allocation") or {}).get("state")
                        == "no_team_required"
                    )
                    and not (task.get("execution") or {}).get("materials_committed")):
                task = self._publish_materials(task)
                receipt["execution"] = task.get("execution")
        committed_at = self.clock() if self.clock is not None else ""
        receipt_result = None
        if self.plan_receipts is not None:
            receipt = {
                "schema_version": "oc.plan-commit-receipt/1",
                "receipt_id": receipt_id, "project": slug,
                "plan_digest": expected, "committed_at": committed_at,
                "committed_by": self.actor().principal_id,
                "root_key": preview["root_key"],
                "root_task_ref": task_ref(task_ids[preview["root_key"]]),
                "inspection": preview["inspection"],
                "advisors": preview["advisors"], "spec": preview["spec"],
                "tasks": [
                    {
                        **row,
                        "task_id": task_ids[row["key"]],
                        "task_ref": task_ref(task_ids[row["key"]]),
                    }
                    for row in preview["tasks"]
                ],
                "edges": [
                    {"parent_key": parent, "child_key": row["key"],
                     "parent_task_id": task_ids[parent],
                     "child_task_id": task_ids[row["key"]]}
                    for row in preview["tasks"] for parent in row["depends_on"]
                ],
            }
            receipt_result = self.plan_receipts.append_commit(receipt)
        return {
            "ok": True, "schema": "oc.task-plan-commit/3",
            "project": slug,
            "plan_digest": expected, "tasks": receipts,
            "root_id": task_ids[preview["root_key"]],
            "task_ids": task_ids, "team": preview["team"],
            "receipt": receipt_result or {"ref": receipt_ref, "receipt": None},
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
        lane_ref: str | None = None, hand_ref: str | None = None,
        host_selector: str | None = None,
        idempotency_key: str | None = None,
        plan_receipt_ref: str | None = None,
        unattended: bool | None = None,
        machine: str | None = None,
        agent: str | None = None,
        _publish_materials: bool = True,
    ) -> dict:
        slug = self._association(project, "create")
        clean_title = str(title or "").strip()
        if not clean_title:
            raise ValueError("title is required")
        deps = list(dict.fromkeys(self._task_id(value) for value in dependencies or ()))
        self._require_dependencies(deps)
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
            lane_ref=lane_ref, hand_ref=hand_ref, host_selector=host_selector,
            idempotency_key=idempotency_key,
            plan_receipt_ref=plan_receipt_ref,
            materials_committed=(str(execution_mode).strip().lower() != "automatic"),
        )
        metadata.update(self._unattended_metadata(
            str(execution_mode).strip().lower(), unattended, machine, agent,
        ))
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
        if spec is not None:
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
            dependencies=deps, metadata=metadata,
        )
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
        if (context_body is not None and _publish_materials
                and execution.get("mode") == "automatic"
                and (
                    execution.get("dispatchable")
                    or normalized_allocation.get("state") == "no_team_required"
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
        execution_mode: str | None = None, lane_ref: str | None = None,
        hand_ref: str | None = None,
        host_selector: str | None = None,
        expected_revision: str | None = None,
        unattended: bool | None = None,
        machine: str | None = None,
        agent: str | None = None,
    ) -> dict:
        selected = self._require_task(task_id, project=project, action="update")
        slug = selected.get("project")
        if title is not None and not str(title).strip():
            raise ValueError("title must not be empty")
        metadata = {}
        if any(value is not None for value in (
            assignee, allocation, execution_mode, lane_ref, hand_ref, host_selector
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
                lane_ref=lane_ref,
                hand_ref=hand_ref,
                host_selector=host_selector,
                materials_committed=materials_committed,
                plan_receipt_ref=selected.get("plan_receipt_ref"),
                idempotency_key=selected.get("idempotency_key"),
            )
        if any(value is not None for value in (execution_mode, unattended, machine, agent)):
            current = selected.get("execution") or {}
            target_mode = str(execution_mode or current.get("mode") or "manual").strip().lower()
            if target_mode != "automatic" and unattended is None and machine is None and agent is None:
                # Switching to manual drops Autopilot instead of refusing.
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
        if (metadata and self.plan_receipts is not None
            and metadata.get("oc_allocation_digest")
            != selected.get("allocation_digest")):
            self._record_change("allocation_changed", selected, {
                "before_digest": selected.get("allocation_digest"),
                "after_digest": metadata.get("oc_allocation_digest"),
                "plan_receipt_ref": selected.get("plan_receipt_ref"),
            })
        return result

    def move_task(self, task_id: str, status: str, *, project: str | None = None,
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
        if target == "done" and self.access_authorize is not None:
            # Completion is an explicit approval action at the Task's scope.
            # Tenant-wide owner/founder status is irrelevant for a Project
            # Task; the Project role decides.
            self.access_authorize(selected.get("project"), "approve")
        elif target == "done" and not self.actor().founder:
            decision = self.completion_decision(str(selected["id"]))
            if not decision["allowed"]:
                raise ValueError(
                    "Task completion evidence is incomplete: "
                    + ", ".join(decision["missing"])
                )
        if target in {"running", "done"}:
            self._require_dependencies_done(selected)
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
            moved = self.move_task(str(selected["id"]), "done",
                                   expected_revision=expected_revision)
            return {**moved, "completion": decision}
        self._require_dependencies_done(selected)
        moved = self.store.move_task(
            str(selected["id"]), status="done", expected_revision=expected_revision,
        )
        self._committed_task(moved["task"], moved)
        return {**moved, "completion": decision}

    def add_dependency(self, task_id: str, depends_on: str, *,
                       project: str | None = None) -> dict:
        """Make one Task wait for another visible Task, whatever their Projects."""

        child = self._require_task(task_id, project=project, action="update")
        parent = self._require_task(depends_on)
        if parent.get("status") == "archived":
            raise ValueError("an archived task cannot become a dependency")
        dependencies = list(dict.fromkeys([
            *child.get("dependencies", []), str(parent["id"])
        ]))
        changed = [
            {**task, "dependencies": dependencies}
            if str(task.get("id")) == str(child.get("id")) else task
            for task in self.store.list_tasks()
        ]
        if problem := cycle_problem(changed):
            raise ValueError(problem)
        result = self.store.replace_dependencies(str(child["id"]), dependencies)
        self._committed_task(result["task"], result)
        if str(parent["id"]) not in (child.get("dependencies") or []):
            self._record_change("dependency_added", child, {
                "parent_task_id": str(parent["id"]),
                "before": list(child.get("dependencies") or []), "after": dependencies,
                "plan_receipt_ref": child.get("plan_receipt_ref"),
            })
        return result

    def remove_dependency(self, task_id: str, depends_on: str, *,
                          project: str | None = None) -> dict:
        child = self._require_task(task_id, project=project, action="update")
        dependency = self._task_id(depends_on)
        dependencies = [
            value for value in child.get("dependencies", [])
            if str(value) != dependency
        ]
        result = self.store.replace_dependencies(str(child["id"]), dependencies)
        self._committed_task(result["task"], result)
        if dependency in (child.get("dependencies") or []):
            self._record_change("dependency_removed", child, {
                "parent_task_id": dependency,
                "before": list(child.get("dependencies") or []), "after": dependencies,
                "plan_receipt_ref": child.get("plan_receipt_ref"),
            })
        return result

    def archive_task(self, task_id: str, *, project: str | None = None) -> dict:
        selected = self._require_task(task_id, project=project, action="delete")
        dependants = [
            task["id"] for task in self.store.list_tasks()
            if selected["id"] in task.get("dependencies", [])
        ]
        if dependants:
            raise ValueError("task is still required by: " + ", ".join(dependants))
        result = self.store.archive_task(str(selected["id"]))
        self._committed_task(selected, result)
        self._record_change("task_archived", selected, {
            "plan_receipt_ref": selected.get("plan_receipt_ref"),
            "revision": selected.get("revision"),
        })
        return result

    def add_comment(self, task_id: str, body: str, *, project: str | None = None) -> dict:
        selected = self._require_task(task_id, project=project, action="create")
        text = str(body or "").strip()
        if not text:
            raise ValueError("comment body is required")
        result = self.store.add_comment(
            str(selected["id"]), text, self.actor().principal_id
        )
        self._committed_task(selected, result)
        return result

    def list_comments(self, task_id: str, *, project: str | None = None) -> dict:
        selected = self._require_task(task_id, project=project)
        comments = self.store.list_comments(str(selected["id"]))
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

    def completion_decision(self, task_id: str) -> dict:
        """Evaluate the server-owned Task completion gate without moving state."""

        return self._task_context.completion(task_id)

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
            f"## Depends on plan keys\n\n{dependencies}"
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
                      action: str = "read") -> dict:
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

    def _require_dependencies_done(self, selected: dict) -> None:
        current = next(
            row for row in self._with_ready(self.store.list_tasks())
            if row["id"] == selected["id"]
        )
        if current.get("status") not in {"ready", "running"}:
            raise ValueError("task dependencies are not complete")

    @staticmethod
    def _unattended_metadata(mode: str, unattended: object, machine: object,
                             agent: object) -> dict:
        """OC Autopilot runs an automatic Task unattended (ADR 0155); manual Tasks never do."""

        if unattended is not None and not isinstance(unattended, bool):
            raise ValueError("unattended must be true or false")
        on = bool(unattended)
        where, kind = machine_value(machine), agent_value(agent)
        if mode != "automatic" and on:
            raise ValueError("Autopilot requires an automatic Task")
        if not on and (where or kind):
            raise ValueError("a machine or Agent can only be chosen for an Autopilot Task")
        return {"oc_unattended": "1" if on else "", "oc_machine": where, "oc_agent": kind}

    def _execution_metadata(self, project: str | None, **values: object) -> dict:
        mode = str(values.get("execution_mode") or "manual").strip().lower()
        if mode not in {"manual", "automatic"}:
            raise ValueError("execution_mode must be manual or automatic")
        lane_ref = str(values.get("lane_ref") or "").strip()
        hand_ref = str(values.get("hand_ref") or "").strip()
        host_selector = str(values.get("host_selector") or "").strip()
        if mode == "automatic" and any((lane_ref, hand_ref, host_selector)):
            raise ValueError(
                "automatic Tasks no longer accept Lane, Host, or exact Agent routing"
            )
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
            # Clear retired routing metadata on every edited Task.
            "oc_lane_ref": "",
            "oc_hand_ref": "",
            "oc_host_selector": "",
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

    def _publish_materials(self, task: dict) -> dict:
        execution = task.get("execution") or {}
        metadata = self._execution_metadata(
            task.get("project"),
            allocation=task.get("allocation"),
            execution_mode=execution.get("mode", "manual"),
            materials_committed=True,
            plan_receipt_ref=task.get("plan_receipt_ref"),
            idempotency_key=task.get("idempotency_key"),
        )
        published = self.store.update_task(
            str(task["id"]), title=None, description=None,
            metadata=metadata,
            expected_revision=str(task.get("revision") or ""),
        )
        self._committed_task(published["task"], published)
        return published["task"]

    def _committed_task(self, task: dict, outcome: dict) -> None:
        self._invalidate_board_cache()
        # ``origin`` marks a change to the Task itself, as opposed to its lease.
        emit_change(self.changes, "work", str(task["id"]), outcome=outcome,
                    scope={"origin": "task"})

    @staticmethod
    def _allocation_dispatchable(allocation: dict, execution_mode: str) -> bool:
        if str(execution_mode).strip().lower() != "automatic":
            return True
        return allocation.get("state") == "assigned" and sum(
            row.get("participation") == "lead"
            for row in allocation.get("assignments", [])
        ) == 1

    def _record_change(self, kind: str, task: dict, facts: dict) -> None:
        if self.plan_receipts is None:
            return
        payload = {
            "schema_version": "oc.work-plan-change/1", "kind": kind,
            "project": task.get("project"), "task_id": str(task["id"]),
            "actor": self.actor().principal_id,
            "occurred_at": self.clock() if self.clock is not None else "",
            "facts": facts,
        }
        self.plan_receipts.append_change({
            **payload, "event_id": evidence_id("work-change", payload),
        })


__all__ = ["NO_PROJECT", "WorkActor", "WorkApplication"]
