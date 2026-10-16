"""Application service for Team's internal operations plane."""

from __future__ import annotations

import hashlib
import secrets
import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import yaml

from oc_app.platform.invocation.permissions import require_permission

from ..domain import daily_time, resource_name, reviewed_taskset
from .ops_ports import TeamEvolutionProvider, TeamOpsRepository
from .ports import ProfileCatalog
from .service import TeamActor, TeamApplication
from .acquisition import TeamAcquisition


_BACKENDS = frozenset({
    "mock", "claude", "codex", "copilot", "cursor", "pi",
    "opencode", "handoff", "azure_openai",
})


@dataclass(slots=True)
class TeamOpsApplication:
    catalog: ProfileCatalog
    team: TeamApplication
    repository: TeamOpsRepository
    provider: TeamEvolutionProvider
    provider_root: Path
    actor: Callable[[], TeamActor]
    clock: Callable[[], str]
    acquisition: TeamAcquisition | None = None
    collaborator: object | None = None
    executions: object | None = None
    learning: object | None = None
    taskset_id: Callable[[], str] = lambda: "tset_" + secrets.token_hex(10)
    run_id: Callable[[], str] = lambda: "trun_" + secrets.token_hex(10)
    routine_id: Callable[[], str] = lambda: "trt_" + secrets.token_hex(10)

    def _acquisition(self) -> TeamAcquisition:
        if self.acquisition is None:
            raise RuntimeError("Team discovery is not configured")
        return self.acquisition

    def _collaborator(self):
        if self.collaborator is None:
            raise RuntimeError("Team Hermes is not configured")
        return self.collaborator

    def _execution(self):
        if self.executions is None:
            return None
        return self.executions.select("team.collaborate", "team-construction")

    def _learning(self):
        if self.learning is None:
            raise RuntimeError("Team background learning is not configured")
        return self.learning

    def learning_overview(self) -> dict: return self._learning().overview()
    def get_learning_task(self, task_id: str) -> dict: return self._learning().get_task(task_id)
    def create_learning_task(self, **command: object) -> dict: return self._learning().create_task(**command)
    async def collect_learning_evidence(self, task_id: str) -> dict: return await self._learning().collect_evidence(task_id)
    def submit_learning_recommendations(self, **command: object) -> dict: return self._learning().submit_recommendations(**command)
    async def decide_learning_recommendation(self, **command: object) -> dict: return await self._learning().decide_recommendation(**command)
    def control_learning_task(self, **command: object) -> dict: return self._learning().control_task(**command)

    def team_assistant_status(self) -> dict:
        self._require_team_optimizer()
        collaborator = self._collaborator()
        descriptor = collaborator.descriptor()
        if descriptor.get("status") == "configured":
            try:
                identity = collaborator.identity()
                tool_plane = identity.get("tool_plane") or {}
                oc_app_plane = tool_plane.get("oc-app") or {}
                ready = oc_app_plane.get("status") == "ready"
                descriptor = {**descriptor,
                    "status": "configured" if ready else "unavailable",
                    "detail": (descriptor.get("detail") if ready
                               else "Team Hermes 已启动，但 OC App 工具面不可用"),
                    "tool_plane": tool_plane,
                    "execution_budget": identity.get("execution_budget")}
            except Exception as error:
                descriptor = {**descriptor, "status": "unavailable",
                              "detail": str(error)[:300]}
        return {"assistant": descriptor}

    async def get_team_assistant_session(self, task_id: str) -> dict:
        self._require_team_optimizer()
        self._acquisition().get_acquisition(task_id)
        value = await asyncio.to_thread(self._collaborator().session, task_id)
        return {"session": value}

    async def start_team_assistant_turn(self, *, task_id: str, message: str) -> dict:
        self._require_team_optimizer()
        task = self._acquisition().get_acquisition(task_id)["task"]
        if not isinstance(message, str) or not message.strip() or len(message) > 4000:
            raise ValueError("消息须为 1..4000 字符")
        task = self._acquisition().add_requirement(
            task_id=task_id, requirement=message.strip(),
            expected_revision=task["revision"])["task"]
        return await self._start_team_assistant_turn(task, message.strip())

    async def _start_team_assistant_turn(self, task: dict, message: str) -> dict:
        command = {"task_id": task["task_id"], "title": task["title"],
                   "message": message,
                   "controller_generation": task["controller_generation"]}
        execution = self._execution()
        if execution is None:
            value = await asyncio.to_thread(self._collaborator().start_turn, **command)
        else:
            value = await asyncio.to_thread(execution.start, command)
        self._acquisition().bind_assistant_run(
            task_id=task["task_id"], run_id=str(value.get("run_id") or ""),
            status=str(value.get("status") or "queued"),
            controller_generation=task["controller_generation"],
        )
        return value

    async def start_acquisition(self, *, brief: str, target_role: str = "",
                                request_key: str = "") -> dict:
        result = self._acquisition().create_acquisition(
            brief=brief, target_role=target_role, request_key=request_key,
        )
        task = result["task"]
        current = task.get("assistant") or {}
        if not result.get("created") and current.get("active_run_id"):
            return {**result, "assistant": current}
        prompt = (
            "从 team/ops 读取这项能力建设，先检查当前团队声明和历史采纳记录，再自动准备可审核的方案。"
            "优先复用已有工具；把来源、适配和验证结果写回同一建设记录。"
            "只有存在会改变结果的关键选择时再提问。"
            f"\n\n建设目标：{task['brief']}"
        )
        try:
            run = await self._start_team_assistant_turn(task, prompt)
            return {**self._acquisition().get_acquisition(task["task_id"]),
                    "created": result.get("created", True), "assistant": run}
        except Exception as error:
            failed = self._acquisition().bind_assistant_run(
                task_id=task["task_id"], run_id="", status="failed", error=str(error),
                controller_generation=task["controller_generation"],
            )
            return {**failed, "created": result.get("created", True),
                    "assistant": {"status": "failed", "error": str(error)[:500]}}

    async def get_team_assistant_run(self, *, task_id: str, run_id: str) -> dict:
        self._require_team_optimizer()
        task = self._acquisition().get_acquisition(task_id)["task"]
        execution = self._execution()
        value = await asyncio.to_thread(
            execution.status if execution is not None else self._collaborator().run, run_id)
        expected_session = "oc_team_" + task_id
        metadata = value.get("metadata") or {}
        if (metadata.get("team_task_id") not in {None, task_id}
                or value.get("session_id") != expected_session):
            raise PermissionError("Team Hermes run does not belong to this construction")
        assistant = task.get("assistant") or {}
        generation = metadata.get("controller_generation")
        if generation is None and assistant.get("active_run_id") == run_id:
            generation = assistant.get("controller_generation")
        superseded = (assistant.get("active_run_id") != run_id
                      or (generation is not None
                          and int(generation) != int(task["controller_generation"])))
        self._acquisition().bind_assistant_run(
            task_id=task_id, run_id=run_id,
            status=str(value.get("status") or "unknown"),
            error=str(value.get("error") or ""),
            controller_generation=generation,
        )
        return {"run": {**value, "superseded": superseded}}

    async def control_team_assistant(self, *, task_id: str, run_id: str,
                                     action: str, pending_id: str = "",
                                     response: str = "", choice: str = "",
                                     message: str = "", mode: str = "steer") -> dict:
        observed = await self.get_team_assistant_run(task_id=task_id, run_id=run_id)
        if observed["run"].get("superseded"):
            raise ValueError("该 Team Hermes 运行已被新的建设要求取代")
        current = self._acquisition().get_acquisition(task_id)["task"].get("assistant") or {}
        if current.get("active_run_id") != run_id:
            raise ValueError("该 Team Hermes 运行已不是当前建设运行")
        client = self._collaborator()
        if action == "stop":
            execution = self._execution()
            value = await asyncio.to_thread(
                execution.cancel_run if execution is not None else client.stop, run_id)
        elif action == "approve":
            value = await asyncio.to_thread(client.approve, run_id, choice)
        elif action == "clarify":
            value = await asyncio.to_thread(client.clarify, run_id, pending_id, response)
        elif action == "message":
            value = await asyncio.to_thread(client.message, run_id, message, mode)
        else:
            raise ValueError("未知 Team Hermes 控制动作")
        return {"run": value}

    def acquisition_sources(self) -> dict:
        result = self._acquisition().acquisition_sources()
        return {**result, "executors": (
            self.executions.descriptors() if self.executions is not None else [])}

    def list_acquisitions(self) -> dict:
        return self._acquisition().list_acquisitions()

    def get_acquisition(self, task_id: str) -> dict:
        return self._acquisition().get_acquisition(task_id)

    def create_acquisition(self, *, brief: str, target_role: str = "",
                           goal: str = "introduce", title: str = "",
                           request_key: str = "") -> dict:
        return self._acquisition().create_acquisition(
            brief=brief, target_role=target_role, goal=goal, title=title,
            request_key=request_key)

    def refine_capability_construction(self, **command: object) -> dict:
        return self._acquisition().refine_goal(**command)

    async def control_acquisition(self, **command: object) -> dict:
        result = self._acquisition().control(**command)
        if command.get("action") != "resume" or not result.get("changed"):
            return result
        task = result["task"]
        try:
            run = await self._start_team_assistant_turn(
                task, "读取最新建设记录和已保存要求，从有效产物继续准备；不要重复已有外部动作。")
            return {**self._acquisition().get_acquisition(task["task_id"]),
                    "changed": True, "assistant": run}
        except Exception as error:
            failed = self._acquisition().bind_assistant_run(
                task_id=task["task_id"], run_id="", status="failed", error=str(error),
                controller_generation=task["controller_generation"])
            return {**failed, "changed": True,
                    "assistant": {"status": "failed", "error": str(error)[:500]}}

    async def search_capabilities(self, *, task_id: str, query: str, sources: list[str], kind: str = "any") -> dict:
        return await self._acquisition().search_capabilities(task_id=task_id, query=query, sources=sources, kind=kind)

    def import_capability(self, *, task_id: str, url: str, kind: str = "skill") -> dict:
        return self._acquisition().import_capability(task_id=task_id, url=url, kind=kind)

    async def stage_capability(self, *, task_id: str, candidate_id: str,
                               component_id: str = "") -> dict:
        return await self._acquisition().stage_capability(
            task_id=task_id, candidate_id=candidate_id, component_id=component_id)

    async def check_capability(self, *, task_id: str, candidate_id: str) -> dict:
        return await self._acquisition().check_capability(
            task_id=task_id, candidate_id=candidate_id)

    def prepare_capability_change(self, **command: object) -> dict:
        return self._acquisition().prepare_change(**command)

    def record_target_validation(self, **command: object) -> dict:
        return self._acquisition().record_target_validation(**command)

    def submit_capability_change(self, **command: object) -> dict:
        return self._acquisition().submit_change(**command)

    def close_capability_construction(self, **command: object) -> dict:
        return self._acquisition().close_without_change(**command)

    def promote_capability(self, *, task_id: str, candidate_id: str,
                           name: str, body: str, evidence: str) -> dict:
        return self._acquisition().promote_capability(
            task_id=task_id, candidate_id=candidate_id, name=name,
            body=body, evidence=evidence)

    def list_providers(self) -> dict:
        self._require_team_optimizer()
        providers = [self.provider.descriptor()]
        if self.executions is not None:
            providers.extend(self.executions.descriptors())
        return {"providers": providers, "count": len(providers)}

    async def overview(self, run_limit: int = 50) -> dict:
        self._require_team_optimizer()
        runs = await self.list_runs(limit=run_limit)
        routines = self.list_routines()
        tasksets = self.list_tasksets()
        providers = self.list_providers()
        return {
            "schema_version": 1,
            "providers": providers["providers"],
            "runs": runs["runs"],
            "routines": routines["routines"],
            "tasksets": tasksets["tasksets"],
            "stats": {
                "candidates": sum(
                    row.get("status") == "candidate" and not row.get("draft_id")
                    for row in runs["runs"]
                ),
                "active_routines": sum(row.get("status") == "active" for row in routines["routines"]),
                "reviewed_tasksets": len(tasksets["tasksets"]),
            },
        }

    def submit_taskset(self, *, skill: str, tasks: list[dict], reviewed: bool,
                       note: str = "") -> dict:
        self._require_team_optimizer()
        skill_name, normalized = reviewed_taskset(
            skill=skill, tasks=tasks, reviewed=reviewed,
        )
        self._skill_body(skill_name)
        taskset_id = self.taskset_id()
        payload = {
            "format": "skillopt_sleep.tasks.v1",
            "taskset_id": taskset_id,
            "project": "one-creator-team",
            "skill": skill_name,
            "reviewed": True,
            "reviewed_by": self.actor().principal_id,
            "reviewed_at": self.clock(),
            "note": str(note or ""),
            "n_sessions": len({str(session) for row in normalized
                               for session in row.get("source_sessions") or []}),
            "tasks": normalized,
        }
        self.repository.put_taskset(taskset_id, payload)
        return {"ok": True, "taskset": self._public_taskset(payload)}

    def list_tasksets(self, skill: str = "") -> dict:
        self._require_team_optimizer()
        selected = resource_name(skill, label="skill name") if skill else ""
        rows = [self._public_taskset(row) for row in self.repository.list_tasksets()
                if not selected or row.get("skill") == selected]
        return {"tasksets": rows, "count": len(rows)}

    async def run_skill_evolution(self, *, skill: str, taskset_id: str,
                                  backend: str = "mock", model: str = "",
                                  max_tasks: int = 40, edit_budget: int = 4,
                                  dry_run: bool = False) -> dict:
        self._require_team_optimizer()
        skill_name = resource_name(skill, label="skill name")
        backend = self._backend(backend)
        taskset, tasks_file = self._taskset(taskset_id, skill_name)
        workspace, target = self._prepare(skill_name)
        started_at = self.clock()
        result = await self.provider.run(
            workspace=workspace, target=target, tasks_file=tasks_file,
            backend=backend, model=str(model or ""),
            max_tasks=self._bounded(max_tasks, "max_tasks", 1, 200),
            edit_budget=self._bounded(edit_budget, "edit_budget", 1, 32),
            dry_run=bool(dry_run),
        )
        stage_id = str(result.get("stage_id") or "")
        if stage_id:
            histories = await self.provider.history(workspace=workspace, limit=3)
            result = next((row for row in histories if row.get("stage_id") == stage_id), result)
        row = {
            "run_id": self.run_id(), "provider": self.provider.name,
            "operation": "skill.evolve", "skill": skill_name,
            "taskset_id": taskset["taskset_id"], "backend": backend,
            "model": str(model or ""), "dry_run": bool(dry_run),
            "requested_by": self.actor().principal_id, "started_at": started_at,
            "ended_at": self.clock(), **dict(result), "draft_id": None,
        }
        self._append_run(row)
        return {"ok": True, "run": self._public_run(row, detail=True)}

    async def list_runs(self, *, status: str = "", limit: int = 50) -> dict:
        self._require_team_optimizer()
        limit = self._bounded(limit, "limit", 1, 200)
        state = self.repository.state()
        rows = [dict(row) for row in state.get("runs") or []]
        promotions = dict(state.get("promotions") or {})
        for row in rows:
            row["draft_id"] = row.get("draft_id") or promotions.get(str(row.get("run_id")))
        seen = {str(row.get("run_id")) for row in rows}
        for routine in state.get("routines") or []:
            if routine.get("status") == "retired":
                continue
            workspace = self._workspace(str(routine.get("skill") or ""))
            try:
                history = await self.provider.history(workspace=workspace, limit=limit)
            except Exception:
                continue
            for raw in history:
                run_id = self._provider_run_id(str(routine.get("skill") or ""), raw)
                if run_id in seen:
                    continue
                rows.append({
                    "run_id": run_id, "provider": self.provider.name,
                    "operation": "skill.evolve", "skill": routine.get("skill"),
                    "taskset_id": routine.get("taskset_id"),
                    "backend": routine.get("backend"), "model": routine.get("model"),
                    "dry_run": False, "requested_by": "system:skillopt-cron",
                    "routine_id": routine.get("routine_id"), **dict(raw),
                    "draft_id": promotions.get(run_id),
                })
                seen.add(run_id)
        if status:
            rows = [row for row in rows if row.get("status") == status]
        rows.sort(key=lambda row: str(row.get("ended_at") or row.get("started_at") or ""), reverse=True)
        public = [self._public_run(row) for row in rows[:limit]]
        return {"runs": public, "count": len(public)}

    async def get_run(self, run_id: str) -> dict:
        self._require_team_optimizer()
        row = await self._find_run(str(run_id))
        return {"ok": True, "run": self._public_run(row, detail=True)}

    async def promote_run(self, *, run_id: str, reason: str = "") -> dict:
        self._require_team_optimizer()
        row = await self._find_run(str(run_id))
        proposal = str(row.get("proposal") or "")
        if row.get("accepted") is not True or not proposal:
            raise ValueError("run has no accepted staged Skill candidate")
        if row.get("draft_id"):
            return {"ok": True, "draft_id": row["draft_id"], "already_promoted": True}
        body = yaml.safe_dump({
            "name": row["skill"],
            "source": {"provider": self.provider.name, "run_id": row["run_id"]},
            "skill_md": proposal,
        }, allow_unicode=True, sort_keys=False)
        created = self.team.submit_draft(
            kind="skill_evolution", title=f"优化 Skill：{row['skill']}",
            reason=str(reason or "SkillOpt-Sleep gate 已通过，等待人工审核。"),
            effect="批准后仅授权把候选写回 Contexture Skill 并走 PR，不直接覆盖声明。",
            name=str(row["skill"]), target_scope="resource", body=body,
            project="one-creator", source="team-construction:skillopt-sleep",
            idempotency_key=row["run_id"],
        )
        draft_id = created["draft"]["draft_id"]
        self._remember_draft(row["run_id"], draft_id)
        return {"ok": True, "draft_id": draft_id, "draft": created["draft"]}

    def list_routines(self, status: str = "") -> dict:
        self._require_team_optimizer()
        rows = [dict(row) for row in self.repository.state().get("routines") or []]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        rows.sort(key=lambda row: str(row.get("created_at") or ""), reverse=True)
        return {"routines": [self._public_routine(row) for row in rows], "count": len(rows)}

    async def create_routine(self, *, name: str, skill: str, taskset_id: str,
                             hour: int = 3, minute: int = 17,
                             backend: str = "mock", model: str = "",
                             max_tasks: int = 40, edit_budget: int = 4) -> dict:
        self._require_team_optimizer()
        routine_name = resource_name(name, label="routine name")
        skill_name = resource_name(skill, label="skill name")
        hour, minute = daily_time(hour, minute)
        backend = self._backend(backend)
        _taskset, tasks_file = self._taskset(taskset_id, skill_name)
        state = self.repository.state()
        if any((row.get("name") == routine_name or row.get("skill") == skill_name)
               and row.get("status") != "retired"
               for row in state.get("routines") or []):
            raise ValueError("a Team routine already owns this name or Skill workspace")
        workspace, target = self._prepare(skill_name)
        scheduled = await self.provider.schedule(
            workspace=workspace, target=target, tasks_file=tasks_file,
            backend=backend, model=str(model or ""),
            max_tasks=self._bounded(max_tasks, "max_tasks", 1, 200),
            edit_budget=self._bounded(edit_budget, "edit_budget", 1, 32),
            hour=hour, minute=minute,
        )
        if scheduled.get("installed") is not True:
            raise RuntimeError(str(scheduled.get("detail") or "SkillOpt cron unavailable"))
        row = {
            "routine_id": self.routine_id(), "name": routine_name,
            "operation": "skill.evolve", "provider": self.provider.name,
            "skill": skill_name, "taskset_id": taskset_id,
            "backend": backend, "model": str(model or ""),
            "max_tasks": max_tasks, "edit_budget": edit_budget,
            "schedule": {"kind": "daily", "hour": hour, "minute": minute},
            "authority_ceiling": "propose", "status": "active",
            "created_by": self.actor().principal_id, "created_at": self.clock(),
        }
        state.setdefault("routines", []).append(row)
        self.repository.save_state(state)
        return {"ok": True, "routine": self._public_routine(row)}

    async def disable_routine(self, routine_id: str) -> dict:
        self._require_team_optimizer()
        state, index, row = self._routine(routine_id)
        if row.get("status") != "active":
            raise ValueError("routine is not active")
        result = await self.provider.unschedule(workspace=self._workspace(row["skill"]))
        if result.get("removed") is not True:
            raise RuntimeError(str(result.get("detail") or "SkillOpt cron removal failed"))
        updated = {**row, "status": "disabled", "updated_at": self.clock()}
        state["routines"][index] = updated
        self.repository.save_state(state)
        return {"ok": True, "routine": self._public_routine(updated)}

    async def restore_routine(self, routine_id: str) -> dict:
        self._require_team_optimizer()
        state, index, row = self._routine(routine_id)
        if row.get("status") != "disabled":
            raise ValueError("routine is not disabled")
        _taskset, tasks_file = self._taskset(row["taskset_id"], row["skill"])
        workspace, target = self._prepare(row["skill"])
        schedule = row["schedule"]
        result = await self.provider.schedule(
            workspace=workspace, target=target, tasks_file=tasks_file,
            backend=row["backend"], model=row.get("model") or "",
            max_tasks=int(row["max_tasks"]), edit_budget=int(row["edit_budget"]),
            hour=int(schedule["hour"]), minute=int(schedule["minute"]),
        )
        if result.get("installed") is not True:
            raise RuntimeError(str(result.get("detail") or "SkillOpt cron unavailable"))
        updated = {**row, "status": "active", "updated_at": self.clock()}
        state["routines"][index] = updated
        self.repository.save_state(state)
        return {"ok": True, "routine": self._public_routine(updated)}

    async def run_routine_now(self, routine_id: str, *, dry_run: bool = False) -> dict:
        self._require_team_optimizer()
        _state, _index, row = self._routine(routine_id)
        return await self.run_skill_evolution(
            skill=row["skill"], taskset_id=row["taskset_id"],
            backend=row["backend"], model=row.get("model") or "",
            max_tasks=int(row["max_tasks"]), edit_budget=int(row["edit_budget"]),
            dry_run=dry_run,
        )

    def _require_team_optimizer(self) -> None:
        require_permission(self.actor().permissions, "team.optimize")
        self.team.require_tenant("update")

    def _skill_body(self, skill: str) -> bytes:
        body = self.catalog.skill_body(skill)
        if body is None:
            raise KeyError(skill)
        return body

    def _workspace(self, skill: str) -> Path:
        return Path(self.provider_root) / "workspaces" / resource_name(skill, label="skill name")

    def _prepare(self, skill: str) -> tuple[Path, Path]:
        workspace = self._workspace(skill)
        workspace.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = self.provider.prepare(
            workspace, skill_name=skill, body=self._skill_body(skill),
            description="OC Contexture Team Skill candidate workspace",
        )
        return workspace, target

    def _taskset(self, taskset_id: str, skill: str) -> tuple[dict, Path]:
        value = self.repository.get_taskset(str(taskset_id))
        if value is None:
            raise KeyError(taskset_id)
        if value.get("reviewed") is not True or value.get("skill") != skill:
            raise ValueError("reviewed taskset does not belong to target skill")
        return value, self.repository.taskset_path(str(taskset_id))

    @staticmethod
    def _backend(value: str) -> str:
        backend = str(value or "mock")
        if backend not in _BACKENDS:
            raise ValueError("unsupported SkillOpt backend")
        return backend

    @staticmethod
    def _bounded(value: object, label: str, minimum: int, maximum: int) -> int:
        if type(value) is not int or not minimum <= value <= maximum:
            raise ValueError(f"{label} must be between {minimum} and {maximum}")
        return value

    def _append_run(self, row: dict) -> None:
        state = self.repository.state()
        state.setdefault("runs", []).append(row)
        state["runs"] = state["runs"][-200:]
        self.repository.save_state(state)

    async def _find_run(self, run_id: str) -> dict:
        state = self.repository.state()
        stored = next((dict(item) for item in state.get("runs") or []
                       if item.get("run_id") == run_id), None)
        if stored is not None:
            stored["draft_id"] = stored.get("draft_id") or (
                state.get("promotions") or {}).get(run_id)
            return stored
        for routine in state.get("routines") or []:
            skill = str(routine.get("skill") or "")
            for raw in await self.provider.history(
                workspace=self._workspace(skill), limit=100,
            ):
                if self._provider_run_id(skill, raw) == run_id:
                    return {
                        "run_id": run_id, "provider": self.provider.name,
                        "operation": "skill.evolve", "skill": skill,
                        "taskset_id": routine.get("taskset_id"),
                        "backend": routine.get("backend"), "model": routine.get("model"),
                        "dry_run": False, "requested_by": "system:skillopt-cron",
                        "routine_id": routine.get("routine_id"), **dict(raw),
                        "draft_id": (state.get("promotions") or {}).get(run_id),
                    }
        raise KeyError(run_id)

    def _remember_draft(self, run_id: str, draft_id: str) -> None:
        state = self.repository.state()
        state.setdefault("promotions", {})[run_id] = draft_id
        for index, row in enumerate(state.get("runs") or []):
            if row.get("run_id") == run_id:
                state["runs"][index] = {**row, "draft_id": draft_id}
                break
        self.repository.save_state(state)

    def _routine(self, routine_id: str) -> tuple[dict, int, dict]:
        state = self.repository.state()
        index = next((i for i, row in enumerate(state.get("routines") or [])
                      if row.get("routine_id") == routine_id), None)
        if index is None:
            raise KeyError(routine_id)
        return state, index, dict(state["routines"][index])

    def _provider_run_id(self, skill: str, row: dict) -> str:
        value = f"{self.provider.name}\0{skill}\0{row.get('stage_id') or row.get('night')}"
        return "trun_" + hashlib.sha256(value.encode()).hexdigest()[:20]

    @staticmethod
    def _public_taskset(row: dict) -> dict:
        return {key: row.get(key) for key in (
            "taskset_id", "skill", "reviewed", "reviewed_by", "reviewed_at",
            "note", "n_sessions",
        )} | {"task_count": len(row.get("tasks") or [])}

    @staticmethod
    def _public_run(row: dict, detail: bool = False) -> dict:
        value = dict(row)
        proposal = str(value.pop("proposal", "") or "")
        value["has_proposal"] = bool(proposal)
        if detail and proposal:
            value["proposal"] = proposal
        return value

    @staticmethod
    def _public_routine(row: dict) -> dict:
        return dict(row)


__all__ = ["TeamOpsApplication"]
