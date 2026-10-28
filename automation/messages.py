"""Deterministic Message mapping for automatic Task execution."""

from __future__ import annotations

from dataclasses import dataclass
from oc_app.modules.message.api import MessageSink


@dataclass(frozen=True, slots=True)
class AutomationMessages:
    sink: MessageSink

    @staticmethod
    def _facts(observed: dict) -> tuple[dict, dict, str, str, str]:
        attempt = observed.get("attempt")
        session = observed.get("session")
        if not isinstance(attempt, dict) or not isinstance(session, dict):
            raise ValueError("Automation observation is missing Attempt or Session")
        project = str(attempt.get("project") or "").strip()
        task_id = str(attempt.get("task_id") or "").strip()
        attempt_id = str(attempt.get("attempt_id") or "").strip()
        if not project or not task_id or not attempt_id:
            raise ValueError("Automation observation has incomplete identity")
        return attempt, session, project, task_id, attempt_id

    def waiting(self, observed: dict) -> dict:
        attempt, session, project, task_id, attempt_id = self._facts(observed)
        attempt_ref = f"automation://attempt/{attempt_id}"
        existing = self.sink.open_for(
            message_type="automation.hitl.waiting", subject_ref=attempt_ref,
        )
        if existing:
            return {"ok": True, "created": False, "message": existing[0]}
        refs = tuple(str(value) for value in session.get("pending_elicitation_refs") or ())
        if not refs:
            raise RuntimeError("waiting_human observation has no elicitation ref")
        session_ref = str(session.get("ref") or "").strip()
        if not session_ref:
            raise ValueError("Automation observation has no Session ref")
        return self.sink.publish(
            source_event_key=f"waiting:{attempt_id}:{refs[0]}",
            message_type="automation.hitl.waiting",
            summary=f"Task #{task_id} 的自动执行正在等你回答",
            instruction="进入执行现场回答 Agent 的问题；未处理前自动执行保持暂停。",
            evidence_refs=(attempt_ref, f"kanban://{project}/_work/{task_id}"),
            subject_refs=(
                f"project://{project}", f"kanban://{project}/_work/{task_id}", attempt_ref,
                f"session://omnigent/{session_ref}",
            ),
            occurred_at=str(session.get("observed_at") or attempt.get("updated_at") or ""),
        )

    def resolve_waiting(self, observed: dict, *, resolved_at: str = "") -> tuple[dict, ...]:
        attempt, _session, _project, _task_id, attempt_id = self._facts(observed)
        attempt_ref = f"automation://attempt/{attempt_id}"
        open_messages = self.sink.open_for(
            message_type="automation.hitl.waiting", subject_ref=attempt_ref,
        )
        return tuple(self.sink.resolve(
            source_event_key=str(message["source_event_key"]),
            resolved_at=resolved_at or str(attempt.get("updated_at") or ""),
        ) for message in open_messages)

    def resolve_stale_waiting(self, active_attempt_ids: set[str],
                              known_attempt_ids: set[str], *, resolved_at: str) -> int:
        """Resolve waiting Messages whose known Attempt is no longer paused.

        Unknown Attempt references fail closed: a bounded repository read must
        first prove that OC owns the historical Attempt before its actionable
        Message can be removed.  Active Prefect pauses are always preserved.
        """

        resolved = 0
        prefix = "automation://attempt/"
        for row in self.sink.open(message_type="automation.hitl.waiting"):
            subjects = tuple(str(value) for value in row.get("subject_refs") or ())
            attempt_ref = next((value for value in subjects if value.startswith(prefix)), "")
            attempt_id = attempt_ref.removeprefix(prefix) if attempt_ref else ""
            if not attempt_id or attempt_id not in known_attempt_ids:
                continue
            if attempt_id in active_attempt_ids:
                continue
            self.sink.resolve(
                source_event_key=str(row["source_event_key"]), resolved_at=resolved_at,
            )
            resolved += 1
        return resolved

    @staticmethod
    def _attempt_task(observed: dict) -> tuple[dict, dict, str, str, str]:
        attempt = observed.get("attempt")
        task = observed.get("task")
        if not isinstance(attempt, dict) or not isinstance(task, dict):
            raise ValueError("Automation outcome is missing Attempt or Task")
        project = str(attempt.get("project") or "").strip()
        task_id = str(attempt.get("task_id") or task.get("id") or "").strip()
        attempt_id = str(attempt.get("attempt_id") or "").strip()
        if not project or not task_id or not attempt_id:
            raise ValueError("Automation outcome has incomplete identity")
        return attempt, task, project, task_id, attempt_id

    def blocked(self, observed: dict, *, reason: str) -> dict | None:
        attempt, _task, project, task_id, attempt_id = self._attempt_task(observed)
        attempt_ref = f"automation://attempt/{attempt_id}"
        if self.sink.open_for(
            message_type="automation.hitl.waiting", subject_ref=attempt_ref,
        ):
            return None
        existing = self.sink.open_for(
            message_type="automation.attempt.blocked", subject_ref=attempt_ref,
        )
        if existing:
            return {"ok": True, "created": False, "message": existing[0]}
        occurred_at = str(attempt.get("updated_at") or "").strip()
        if not occurred_at:
            raise ValueError("blocked Attempt has no occurrence timestamp")
        return self.sink.publish(
            source_event_key=f"blocked:{attempt_id}:{occurred_at}",
            message_type="automation.attempt.blocked",
            summary=f"Task #{task_id} 的自动执行已阻塞",
            instruction="查看 Task 的状态与执行证据，修正原因后再恢复自动执行。",
            evidence_refs=(attempt_ref, f"kanban://{project}/_work/{task_id}"),
            subject_refs=(f"project://{project}", f"kanban://{project}/_work/{task_id}",
                          attempt_ref),
            occurred_at=occurred_at,
        )

    def resolve_blocked(self, observed: dict, *, resolved_at: str = "") -> tuple[dict, ...]:
        attempt, _task, project, task_id, _attempt_id = self._attempt_task(observed)
        # A retry creates a new Attempt but it is still the same user-facing
        # Task.  Once that Task resumes or succeeds, every superseded blocked
        # Attempt becomes history and must leave Today's actionable inbox.
        rows = self.sink.open_for(
            message_type="automation.attempt.blocked",
            subject_ref=f"kanban://{project}/_work/{task_id}",
        )
        return tuple(self.sink.resolve(
            source_event_key=str(row["source_event_key"]),
            resolved_at=resolved_at or str(attempt.get("updated_at") or ""),
        ) for row in rows)

    def completed(self, observed: dict) -> dict:
        attempt, _task, project, task_id, attempt_id = self._attempt_task(observed)
        return self.sink.publish(
            source_event_key=f"completed:{attempt_id}",
            message_type="automation.attempt.completed",
            summary=f"Task #{task_id} 的自动执行已完成",
            instruction="",
            evidence_refs=(f"automation://attempt/{attempt_id}",),
            subject_refs=(f"project://{project}", f"kanban://{project}/_work/{task_id}",
                          f"automation://attempt/{attempt_id}"),
            occurred_at=str(attempt.get("completed_at") or attempt.get("updated_at") or ""),
        )

    def unroutable(self, project: str, task: dict, *, reason_code: str,
                   observed_at: str) -> dict:
        task_id = str(task.get("id") or "").strip()
        revision = str(task.get("revision") or "").strip()
        if not task_id or not revision:
            raise ValueError("unroutable Task has incomplete identity")
        labels = {
            "materials": "执行材料尚未提交",
            "project_disabled": "项目自动执行未启用",
            "workspace": "项目工作区配置不完整",
            "runner": "没有可用的自动执行槽位",
            "agent": "Agent 与执行槽位不兼容",
            "host": "执行主机当前不可用",
            "configuration": "自动执行配置不完整",
        }
        label = labels.get(reason_code, labels["configuration"])
        task_ref = f"kanban://{project}/_work/{task_id}"
        existing = self.sink.open_for(
            message_type="automation.dispatch.unroutable", subject_ref=task_ref,
        )
        if existing:
            return {"ok": True, "created": False, "message": existing[0]}
        return self.sink.publish(
            source_event_key=(
                f"unroutable:{project}:{task_id}:{revision}:{reason_code}:{observed_at}"
            ),
            message_type="automation.dispatch.unroutable",
            summary=f"Task #{task_id} 无法自动派发：{label}",
            instruction="打开 Task 与项目自动化配置，修正执行材料、Runner、Agent 或 Host 绑定。",
            evidence_refs=(task_ref,),
            subject_refs=(f"project://{project}", task_ref),
            occurred_at=observed_at,
        )

    def resolve_unroutable(self, project: str, task_id: str, *, resolved_at: str) -> tuple[dict, ...]:
        rows = self.sink.open_for(
            message_type="automation.dispatch.unroutable",
            subject_ref=f"kanban://{project}/_work/{task_id}",
        )
        return tuple(self.sink.resolve(
            source_event_key=str(row["source_event_key"]), resolved_at=resolved_at,
        ) for row in rows)

    def resolve_stale_unroutable(self, project: str, active_task_ids: set[str], *,
                                 resolved_at: str) -> int:
        project_ref = f"project://{project}"
        resolved = 0
        for row in self.sink.open(message_type="automation.dispatch.unroutable"):
            subjects = tuple(str(value) for value in row.get("subject_refs") or ())
            if project_ref not in subjects:
                continue
            task_subject = next(
                (value for value in subjects if value.startswith(f"kanban://{project}/_work/")),
                "",
            )
            task_id = task_subject.rsplit("/", 1)[-1] if task_subject else ""
            if task_id and task_id not in active_task_ids:
                self.sink.resolve(
                    source_event_key=str(row["source_event_key"]), resolved_at=resolved_at,
                )
                resolved += 1
        return resolved

    @staticmethod
    def unroutable_reason(error: Exception) -> str | None:
        detail = str(error).lower()
        if "materials" in detail or "not automatic" in detail:
            return "materials"
        if "automation is not enabled" in detail:
            return "project_disabled"
        if "workspace" in detail:
            return "workspace"
        if "agent" in detail or "harness" in detail or "hand " in detail:
            return "agent"
        if "runner" in detail or "execution slot" in detail:
            return "runner"
        if "host" in detail or "machine" in detail:
            return "host"
        if "resolver is unavailable" in detail or "returned no" in detail or "incomplete" in detail:
            return "configuration"
        return None


__all__ = ["AutomationMessages"]
