"""Project-scoped Task and DAG use cases with Kanboard as the only authority."""

from __future__ import annotations

import hashlib
import json
import base64
import binascii
from collections.abc import Callable
from dataclasses import dataclass, field
from re import fullmatch
from threading import Lock
from time import monotonic
from typing import Any

from oc_app.modules.memory.domain import task_context_ref

from ..domain import (
    annotate_dag_membership, cycle_problem, graph_projection, ready_ids,
    task_family,
)
from ..policies import (
    MANAGED_CONTEXT_DOCUMENTS, completion_decision, direct_handoff_sources,
)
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
    team: Any | None = None
    project_slugs: Callable[[], tuple[str, ...]] | None = None
    _board_cache: dict[str, tuple[float, list[dict]]] = field(
        default_factory=dict, init=False, repr=False,
    )
    _board_cache_lock: Any = field(default_factory=Lock, init=False, repr=False)

    @staticmethod
    def board_for(project: str) -> str:
        return f"{project}/_work"

    def list_tasks(self, project: str, *, include_archived: bool = False,
                   limit: int = 500) -> dict:
        slug = self._project(project)
        bounded = max(1, min(int(limit), 1000))
        tasks = self._project_tasks(slug, include_archived=include_archived)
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
        # Archived downstream links must not change the DAG identity of a live Task.
        # Archived Tasks still get a coherent historical projection when opened directly.
        project_tasks = self._project_tasks(
            slug, include_archived=selected.get("status") == "archived",
        )
        return next(
            task for task in project_tasks
            if str(task.get("id")) == str(selected.get("id"))
        )

    def ready_tasks(self, project: str, *, limit: int = 200) -> dict:
        slug = self._project(project)
        bounded = max(1, min(int(limit), 500))
        tasks = self._project_tasks(slug)
        rows = [
            task for task in tasks
            if task.get("status") == "ready"
            and (
                (task.get("execution") or {}).get("mode") != "automatic"
                or (task.get("execution") or {}).get("materials_committed") is True
            )
        ]
        return {"project": slug, "board": self.board_for(slug),
                "count": min(len(rows), bounded), "tasks": rows[:bounded],
                "truncated": len(rows) > bounded}

    def task_graph(self, project: str, *, task_id: str | None = None,
                   limit: int = 1000) -> dict:
        slug = self._project(project)
        tasks = self._project_tasks(slug)
        root_id = ""
        if task_id:
            root_id, tasks = task_family(tasks, self._task_id(task_id))
        return graph_projection(
            tasks, project=slug, board=self.board_for(slug),
            root_id=root_id, limit=limit,
        )

    def task_board(self, *, project: str | None = None, status: str,
                   query: str = "", cursor: str | None = None,
                   limit: int = 20, level: str = "root") -> dict:
        """Return one bounded board column at the affair or execution level.

        The human-facing board defaults to Root Tasks: one card is one complete
        affair.  Internal attention projections may explicitly request every
        execution Task without creating a second Kanboard authority.
        """
        selected_status = str(status or "").strip().lower()
        if selected_status not in {"todo", "ready", "running", "blocked", "done"}:
            raise ValueError("status must be todo, ready, running, blocked, or done")
        selected_level = str(level or "root").strip().lower()
        if selected_level not in {"root", "all"}:
            raise ValueError("level must be root or all")
        projects = self._board_projects(project)
        needle = str(query or "").strip().casefold()
        rows: list[dict] = []
        for slug in projects:
            for task in self._board_project_tasks(slug):
                task.setdefault("project", slug)
                task.setdefault("board", self.board_for(slug))
                if selected_level == "root" and (task.get("dag") or {}).get("role") != "root":
                    continue
                if task.get("status") != selected_status:
                    continue
                if needle and needle not in " ".join((
                    str(task.get("title") or ""), str(task.get("description") or ""),
                    str(task.get("assignee") or ""), slug,
                )).casefold():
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
            "status": selected_status, "project": project or None,
            "query": query, "count": len(page), "total": len(rows),
            "tasks": page,
            "next_cursor": (
                self._encode_board_cursor(self._board_sort_key(page[-1]))
                if len(rows) > bounded else None
            ),
        }

    def task_records(self, project: str, *, query: str = "",
                     cursor: str | None = None, limit: int = 30) -> dict:
        """Page Root Tasks, including archived affairs, for Memory browsing.

        Kanboard remains the lifecycle authority. This projection only helps a
        person find Task-scoped Markdown whose body is owned by Memory.
        """
        slug = self._project(project)
        needle = str(query or "").strip().casefold()
        rows: list[dict] = []
        for task in self._project_tasks(slug, include_archived=True):
            if (task.get("dag") or {}).get("role") != "root":
                continue
            if needle and needle not in " ".join((
                str(task.get("title") or ""), str(task.get("description") or ""),
                str(task.get("assignee") or ""), slug,
            )).casefold():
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
            "project": slug, "query": query,
            "count": len(page), "total": len(rows), "tasks": page,
            "next_cursor": (
                self._encode_board_cursor(self._board_sort_key(page[-1]))
                if len(rows) > bounded else None
            ),
        }

    def task_dag(self, project: str, task_id: str, *, limit: int = 100) -> dict:
        """Load one structurally complete Root Task DAG; never guess or truncate it."""
        slug = self._project(project)
        selected_id = self._task_id(task_id)
        selected = self.store.get_task(slug, selected_id)
        if selected is None:
            raise KeyError(task_id)
        # The active board excludes archived Tasks, but a direct historical
        # link must still reopen the completed affair and its execution DAG.
        tasks = self._project_tasks(
            slug, include_archived=selected.get("status") == "archived",
        )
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
            family, project=slug, board=self.board_for(slug),
            root_id=root_id, limit=bounded,
        )
        graph["root_id"] = root_id
        graph["selected_id"] = selected_id
        graph["truncated"] = False
        graph["schema_version"] = "oc.task-dag/2"
        return graph

    def _board_projects(self, project: str | None) -> tuple[str, ...]:
        if project:
            return (self._project(project),)
        actor = self.actor()
        declared = tuple(self.project_slugs() if self.project_slugs else actor.allowed_projects)
        visible = declared if actor.founder else tuple(
            slug for slug in declared if slug in actor.allowed_projects
        )
        return tuple(dict.fromkeys(sorted(visible)))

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

    def planning_context(self, project: str, *, task_limit: int = 200) -> dict:
        """Return the live evidence needed to plan without creating shadow state."""
        slug = self._project(project)
        roster = (self.team.list_roster().get("roles", [])
                  if self.team is not None and callable(getattr(self.team, "list_roster", None))
                  else [])
        applicable = [
            {**row, "role_ref": f"team/{row['name']}"} for row in roster
            if isinstance(row, dict) and row.get("project") in {"*", slug}
            and str(row.get("name") or "")
        ]
        return {
            "project": slug,
            "board": self.board_for(slug),
            "existing_work": self.list_tasks(slug, limit=task_limit),
            "team": {
                "count": len(applicable),
                "profiles": applicable,
                "assignment_rule": (
                    "Team Profile is optional. Unassigned automatic Tasks use the Project's "
                    "configured execution slot; an assigned Task freezes the Profile Hand."
                ),
            },
        }

    def validate_plan(
        self, project: str, tasks: list[dict], *, root_key: str,
        advisors: list[str] | None = None, spec: dict | None = None,
    ) -> dict:
        """Validate a complete affair whose final acceptance Task is ``root_key``."""
        slug = self._project(project)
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
            assignee = str(raw.get("assignee") or "").strip()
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

            hand = ""
            if assignee:
                try:
                    assignment = self._resolve_plan_profile(slug, assignee)
                    hand = str(assignment["hand"])
                except (KeyError, PermissionError, RuntimeError, ValueError) as error:
                    problems.append({"path": f"{path}.assignee", "message": str(error)})
            normalized.append({
                "key": key,
                "title": title,
                "outcome": outcome,
                "acceptance": acceptance,
                "required_capabilities": capabilities,
                "depends_on": dependencies,
                "assignee": assignee or None,
                "execution_mode": mode,
                "hand": hand or None,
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
            except (KeyError, PermissionError, RuntimeError, ValueError) as error:
                problems.append({"path": f"advisors[{index}]", "message": str(error)})

        gaps = [
            {"task": row["key"], "required_capabilities": row["required_capabilities"]}
            for row in normalized
            if row["required_capabilities"] and not row["assignee"]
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
            "schema": "oc.task-plan/2", "project": slug,
            "root_key": selected_root,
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
                    str(row["assignee"]) for row in normalized if row["assignee"]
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

    def commit_plan(
        self, project: str, tasks: list[dict], *, plan_digest: str,
        root_key: str,
        advisors: list[str] | None = None, spec: dict | None = None,
    ) -> dict:
        """Commit one validated preview as idempotent Tasks and dependency edges."""
        preview = self.validate_plan(
            project, tasks, root_key=root_key, advisors=advisors, spec=spec,
        )
        if not preview["valid"]:
            details = "; ".join(
                f"{item['path']}: {item['message']}" for item in preview["problems"]
            )
            raise ValueError("plan is invalid: " + details)
        expected = str(plan_digest or "").strip()
        if expected != preview["plan_digest"]:
            raise ValueError("plan_digest does not match the validated plan")
        self._context_store()  # Fail before the first Task if durable briefs are unavailable.

        slug = preview["project"]
        by_key = {row["key"]: row for row in preview["tasks"]}
        task_ids: dict[str, str] = {}
        receipts: list[dict] = []
        order = self._plan_order(preview["tasks"])
        for key in order:
            row = by_key[key]
            created = self.create_task(
                slug, row["title"], description=row["outcome"],
                dependencies=[task_ids[parent] for parent in row["depends_on"]],
                assignee=row["assignee"], execution_mode=row["execution_mode"],
                acceptance=row["acceptance"],
                required_capabilities=row["required_capabilities"],
                brief=row.get("brief"),
                spec=preview["spec"] if key == preview["root_key"] else None,
                idempotency_key=f"task-plan:{expected}:{key}",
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
                "execution": task.get("execution"),
                "dependencies": list(task.get("dependencies") or []),
                "context_ref": context.get("ref"),
            })

        # Kanboard has no cross-Task transaction. Build the complete native DAG
        # and every brief first, then publish automatic Tasks from the Root
        # backwards. Sources become dispatchable only after the batch exists.
        receipts_by_key = {row["key"]: row for row in receipts}
        for key in reversed(order):
            receipt = receipts_by_key[key]
            task = self.get_task(slug, receipt["task_id"])
            if ((task.get("execution") or {}).get("mode") == "automatic"
                    and not (task.get("execution") or {}).get("materials_committed")):
                task = self._publish_materials(slug, task)
                receipt["execution"] = task.get("execution")
        return {
            "ok": True, "schema": "oc.task-plan-commit/2",
            "project": slug, "board": self.board_for(slug),
            "plan_digest": expected, "tasks": receipts,
            "root_id": task_ids[preview["root_key"]],
            "task_ids": task_ids, "team": preview["team"],
            "graph": self.task_graph(slug, task_id=task_ids[preview["root_key"]]),
        }

    def create_task(
        self, project: str, title: str, *, description: str = "",
        dependencies: list[str] | None = None, assignee: str | None = None,
        execution_mode: str = "manual",
        acceptance: list[str] | None = None,
        required_capabilities: list[str] | None = None,
        brief: str | None = None,
        spec: dict | None = None,
        lane_ref: str | None = None, hand_ref: str | None = None,
        host_selector: str | None = None,
        idempotency_key: str | None = None,
        _publish_materials: bool = True,
    ) -> dict:
        slug = self._project(project)
        clean_title = str(title or "").strip()
        if not clean_title:
            raise ValueError("title is required")
        deps = list(dict.fromkeys(self._task_id(value) for value in dependencies or ()))
        current = self.store.list_tasks(slug, include_archived=True)
        self._existing_active(current, deps)
        metadata = self._execution_metadata(
            slug,
            assignee=assignee, execution_mode=execution_mode,
            lane_ref=lane_ref, hand_ref=hand_ref, host_selector=host_selector,
            idempotency_key=idempotency_key,
            materials_committed=(str(execution_mode).strip().lower() != "automatic"),
        )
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
            self._context_store()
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
            self._context_store()
        self.store.ensure_project(slug)
        created = self.store.create_task(
            slug, title=clean_title, description=str(description or ""),
            dependencies=deps, metadata=metadata,
        )
        if context_body is not None:
            task_id = str(created["task"]["id"])
            existing = None
            if created.get("deduped"):
                try:
                    existing = self._context_store().read(
                        slug, task_id, "brief.md", byte_budget=1,
                    )
                except FileNotFoundError:
                    pass
            if existing is None:
                existing = self._write_managed_context(
                    slug, task_id, "brief.md", context_body,
                )
            created["context"] = existing
        if spec_body is not None:
            task_id = str(created["task"]["id"])
            existing_spec = None
            if created.get("deduped"):
                try:
                    existing_spec = self._context_store().read(
                        slug, task_id, "spec.md", byte_budget=1,
                    )
                except FileNotFoundError:
                    pass
            if existing_spec is None:
                existing_spec = self._write_managed_context(
                    slug, task_id, "spec.md", spec_body,
                )
            created["spec"] = existing_spec
        execution = created["task"].get("execution") or {}
        if (context_body is not None and _publish_materials
                and execution.get("mode") == "automatic"
                and not execution.get("materials_committed")):
            # A Root's whole-affair spec is part of its dispatchable material.
            # Publish only after every requested managed document exists.
            created["task"] = self._publish_materials(slug, created["task"])
        self._invalidate_board_cache(slug)
        return created

    def update_task(
        self, project: str, task_id: str, *, title: str | None = None,
        description: str | None = None, assignee: str | None = None,
        execution_mode: str | None = None, lane_ref: str | None = None,
        hand_ref: str | None = None,
        host_selector: str | None = None,
        expected_revision: str | None = None,
    ) -> dict:
        slug = self._project(project)
        selected = self._require_task(slug, task_id)
        if title is not None and not str(title).strip():
            raise ValueError("title must not be empty")
        metadata = {}
        if any(value is not None for value in (
            assignee, execution_mode, lane_ref, hand_ref, host_selector
        )):
            current_mode = str((selected.get("execution") or {}).get("mode") or "manual")
            target_mode = str(execution_mode or current_mode)
            materials_committed = (
                True if target_mode == "manual"
                else bool((selected.get("execution") or {}).get("materials_committed"))
                if current_mode == "automatic"
                else False
            )
            metadata = self._execution_metadata(
                slug,
                assignee=assignee if assignee is not None else selected.get("assignee"),
                execution_mode=(execution_mode if execution_mode is not None
                                else (selected.get("execution") or {}).get("mode", "manual")),
                lane_ref=lane_ref,
                hand_ref=hand_ref,
                host_selector=host_selector,
                materials_committed=materials_committed,
            )
        result = self.store.update_task(
            slug, self._task_id(task_id),
            title=str(title).strip() if title is not None else None,
            description=str(description) if description is not None else None,
            metadata=metadata, expected_revision=expected_revision,
        )
        self._invalidate_board_cache(slug)
        return result

    def move_task(self, project: str, task_id: str, status: str,
                  expected_revision: str | None = None) -> dict:
        slug = self._project(project)
        selected = self._require_task(slug, task_id)
        target = str(status or "").lower().strip()
        if target == "ready":
            target = "todo"
        if target not in {"todo", "running", "blocked", "done"}:
            raise ValueError("status must be todo, running, blocked, or done")
        if (target == "done"
                and (selected.get("execution") or {}).get("mode") == "automatic"
                and self.actor().principal_id != "automation://prefect"):
            raise PermissionError(
                "automatic Task completion requires the automation evidence check"
            )
        if target == "done" and not self.actor().founder:
            decision = self.completion_decision(slug, str(selected["id"]))
            if not decision["allowed"]:
                raise ValueError(
                    "Task completion evidence is incomplete: "
                    + ", ".join(decision["missing"])
                )
        if target in {"running", "done"}:
            active = self._with_ready(self.store.list_tasks(slug))
            current = next(row for row in active if row["id"] == selected["id"])
            if current.get("status") not in {"ready", "running"}:
                raise ValueError("task dependencies are not complete")
        result = self.store.move_task(
            slug, self._task_id(task_id), status=target,
            expected_revision=expected_revision,
        )
        self._invalidate_board_cache(slug)
        return result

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
        result = self.store.replace_dependencies(
            slug, self._task_id(task_id), dependencies
        )
        self._invalidate_board_cache(slug)
        return result

    def remove_dependency(self, project: str, task_id: str, depends_on: str) -> dict:
        slug = self._project(project)
        child = self._require_task(slug, task_id)
        dependency = self._task_id(depends_on)
        dependencies = [
            value for value in child.get("dependencies", [])
            if str(value) != dependency
        ]
        result = self.store.replace_dependencies(slug, child["id"], dependencies)
        self._invalidate_board_cache(slug)
        return result

    def archive_task(self, project: str, task_id: str) -> dict:
        slug = self._project(project)
        selected = self._require_task(slug, task_id)
        dependants = [
            task["id"] for task in self.store.list_tasks(slug)
            if selected["id"] in task.get("dependencies", [])
        ]
        if dependants:
            raise ValueError("task is still required by: " + ", ".join(dependants))
        result = self.store.archive_task(slug, selected["id"])
        self._invalidate_board_cache(slug)
        return result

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
        path = self._context_path(project, task_id, ref)
        if path in MANAGED_CONTEXT_DOCUMENTS:
            raise PermissionError(f"{path} is managed by the Task workflow")
        return self._context_store().write(
            project, task_id, path, body,
            expected_etag=expected_etag,
        )

    def append_context(self, subject_ref: str, *, destination: str, body: str,
                       title: str | None = None, expected_etag: str | None = None) -> dict:
        project, task_id, _task = self._context_subject(subject_ref, write=True)
        path = self._context_path(project, task_id, destination)
        if path in MANAGED_CONTEXT_DOCUMENTS:
            raise PermissionError(f"{path} is managed by the Task workflow")
        return self._context_store().append(
            project, task_id, path, body,
            title=title, expected_etag=expected_etag,
        )

    def prepare_context(self, project: str, task_id: str) -> dict:
        """Rebuild the derived upstream handoff before a Task starts.

        The Task DAG remains in Kanboard and the source findings remain in each
        upstream Task Context.  This method only materializes the direct edges
        into the current Task's existing Context tree; it creates no mailbox or
        execution state of its own.
        """
        slug = self._project(project)
        task = self.get_task(slug, task_id)
        findings: dict[str, dict] = {}
        for dependency in task.get("dependencies") or ():
            upstream_id = self._task_id(dependency)
            try:
                findings[upstream_id] = self.read_context(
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
                    "",
                    f"## Task #{source['task_id']}",
                    "",
                    f"Source: {source['finding_ref']}",
                    "",
                    source["content"],
                ))
        body = "\n".join(lines).rstrip() + "\n"
        written = self._write_managed_context(slug, str(task["id"]), "inherited.md", body)
        task_ref = str(task.get("ref") or f"kanban://{slug}/_work/{task['id']}")
        return {
            "task_ref": task_ref,
            "context_ref": task.get("context_ref") or task_context_ref(slug, str(task["id"])),
            "inherited_ref": written["ref"],
            "dependencies": len(task.get("dependencies") or ()),
            "sources": [{key: value for key, value in source.items() if key != "content"}
                        for source in sources],
        }

    def completion_decision(self, project: str, task_id: str) -> dict:
        """Evaluate the server-owned Task completion gate without moving state."""

        slug = self._project(project)
        task = self.get_task(slug, task_id)
        try:
            view = self.context_view(slug, str(task["id"]), byte_budget=262_144)
        except (FileNotFoundError, RuntimeError, ValueError):
            view = {
                "context_ref": task.get("context_ref")
                or task_context_ref(slug, str(task["id"])),
                "documents": [],
            }
        return {
            "task_ref": str(task.get("ref") or f"kanban://{slug}/_work/{task['id']}"),
            **completion_decision(view),
        }

    def context_view(self, project: str, task_id: str,
                     byte_budget: int = 262_144) -> dict:
        slug = self._project(project)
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
                selected = self._context_store().read(
                    slug, str(task["id"]), name, byte_budget=remaining,
                )
            except FileNotFoundError:
                selected = None
            if selected is None:
                documents.append({
                    "name": name, "edge": edge, "audience": audience,
                    "managed": managed, "present": False,
                    "ref": f"{task_context_ref(slug, str(task['id']))}/{name}", "content": "",
                    "bytes": 0, "etag": None, "truncated": False,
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
            "context_ref": task.get("context_ref") or task_context_ref(slug, str(task["id"])),
            "documents": documents,
        }

    def _write_managed_context(self, project: str, task_id: str, path: str,
                               body: str) -> dict:
        return self._context_store().write(
            project, task_id, path, body, expected_etag=None,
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
    def _render_spec(project: str, title: str, spec: dict) -> str:
        lines = [
            "# Affair specification", "",
            "> Managed by OC as the Root Task's whole-affair contract.", "",
            f"Project: project://{project}", f"Title: {title}", "",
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

    def _resolve_plan_profile(self, project: str, name: str) -> dict:
        if self.team is None or not callable(getattr(self.team, "resolve_assignment", None)):
            raise RuntimeError("Team assignment resolver is unavailable")
        assignment = self.team.resolve_assignment(project, name)
        profile = assignment.get("profile") if isinstance(assignment, dict) else None
        if not isinstance(profile, dict) or not str(profile.get("hand") or ""):
            raise RuntimeError("Team assignment resolver returned no Hand")
        return {
            "name": str(profile.get("name") or name),
            "hand": str(profile["hand"]),
            "division": str(profile.get("division") or ""),
            "description": str(profile.get("description") or ""),
        }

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

    def _project(self, project: str) -> str:
        slug = str(project or "").removeprefix("project://").strip()
        if not slug or "/" in slug or len(slug) > 128:
            raise ValueError("project must be a project slug or project:// ref")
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
        prefix = f"{task_context_ref(project, task_id)}/"
        legacy_prefix = f"kanban://{project}/_work/{task_id}/context/"
        value = str(ref)
        if value.startswith(prefix):
            return value[len(prefix):]
        if value.startswith(legacy_prefix):
            return value[len(legacy_prefix):]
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

    def _execution_metadata(self, project: str, **values: object) -> dict:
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
        assignee = str(values.get("assignee") or "").strip()
        hand = ""
        if assignee:
            if self.team is None or not callable(getattr(self.team, "resolve_assignment", None)):
                raise RuntimeError("Team assignment resolver is unavailable")
            assignment = self.team.resolve_assignment(project, assignee)
            profile = assignment.get("profile") if isinstance(assignment, dict) else None
            if not isinstance(profile, dict) or not str(profile.get("hand") or ""):
                raise RuntimeError("Team assignment resolver returned no Hand")
            hand = str(profile["hand"])
        return {
            "oc_assignee": assignee,
            "oc_execution_mode": mode,
            "oc_hand": hand,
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

    def _project_tasks(self, project: str, *, include_archived: bool = False) -> list[dict]:
        return annotate_dag_membership(self._with_ready(self.store.list_tasks(
            project, include_archived=include_archived,
        )))

    def _board_project_tasks(self, project: str) -> list[dict]:
        """Coalesce the five concurrent column reads into one Provider read.

        This is a short-lived read-through optimization, not an authority: every
        mutation clears it and the next window re-derives membership from
        Kanboard links.
        """
        now = monotonic()
        with self._board_cache_lock:
            cached = self._board_cache.get(project)
            if cached is not None and now - cached[0] < 15:
                return [dict(task) for task in cached[1]]
            tasks = self._project_tasks(project)
            self._board_cache[project] = (monotonic(), tasks)
            return [dict(task) for task in tasks]

    def _invalidate_board_cache(self, project: str) -> None:
        with self._board_cache_lock:
            self._board_cache.pop(project, None)

    def _publish_materials(self, project: str, task: dict) -> dict:
        execution = task.get("execution") or {}
        metadata = self._execution_metadata(
            project,
            assignee=task.get("assignee"),
            execution_mode=execution.get("mode", "manual"),
            materials_committed=True,
        )
        published = self.store.update_task(
            project, str(task["id"]), title=None, description=None,
            metadata=metadata,
            expected_revision=str(task.get("revision") or ""),
        )
        self._invalidate_board_cache(project)
        return published["task"]


__all__ = ["WorkActor", "WorkApplication"]
