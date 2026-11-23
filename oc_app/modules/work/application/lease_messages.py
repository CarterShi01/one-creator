"""Deterministic Message mapping for Task leases and dispatch.

Messages carry attention, never Task content: no question text, lease token or
progress detail leaves Work through this projection.  Each dispatch scope (one
Project, or the Tasks without a Project) has at most one open ``available``
Message, so a busy queue never floods the Inbox.
"""

from __future__ import annotations

from dataclasses import dataclass

from oc_app.kernel.references import task_ref
from oc_app.modules.automation.api import MessageSink

from ..policies.task_lease import WAKE_INSTRUCTION

PRODUCER_ID = "work.dispatch"

_BLOCKED_LABELS = {
    "expired": "多次无人完成",
    "released": "执行者报告无法继续",
    "revoked": "已被人工停止",
}


#: The subject of the dispatch scope of Tasks without a Project.
UNASSIGNED_SCOPE_REF = "work://tasks?project=none"


def _scope_ref(project: str | None) -> str:
    return f"project://{project}" if project else UNASSIGNED_SCOPE_REF


def _subjects(project: str | None, *refs: str) -> tuple[str, ...]:
    return ((f"project://{project}",) if project else ()) + refs


def _lease_ref(lease: dict) -> str:
    return f"task://lease/{lease['lease_id']}"


@dataclass(frozen=True, slots=True)
class LeaseMessages:
    sink: MessageSink

    def _resolve_open(self, message_type: str, subject_ref: str, at: str) -> int:
        rows = self.sink.open_for(message_type=message_type, subject_ref=subject_ref)
        for row in rows:
            self.sink.resolve(source_event_key=str(row["source_event_key"]), resolved_at=at)
        return len(rows)

    # ----------------------------------------------------------- dispatch
    def available(self, project: str | None, *, count: int, at: str) -> dict | None:
        subject = _scope_ref(project)
        if self.sink.open_for(message_type="work.dispatch.available", subject_ref=subject):
            return None
        where = f"项目 {project}" if project else "未归属项目的工作"
        return self.sink.publish(
            source_event_key=f"available:{project or 'none'}:{at}",
            message_type="work.dispatch.available",
            summary=f"{where}有 {int(count)} 个任务等待 Agent 领取",
            instruction=WAKE_INSTRUCTION,
            subject_refs=(subject,),
            occurred_at=at,
        )

    def resolve_available(self, project: str | None, *, at: str) -> int:
        return self._resolve_open("work.dispatch.available", _scope_ref(project), at)

    def unclaimed(self, project: str | None, task: dict, *, at: str) -> dict | None:
        subject = task_ref(task["id"])
        if self.sink.open_for(message_type="work.dispatch.unclaimed", subject_ref=subject):
            return None
        return self.sink.publish(
            source_event_key=f"unclaimed:{task['id']}:{at}",
            message_type="work.dispatch.unclaimed",
            summary=f"Task #{task['id']} 等待较久，仍没有 Agent 领取",
            instruction=(
                "打开你的 Agent，让它进入 OC 的 work/claim 并调用 next-task；"
                "或在 Agent 页检查它是否还能被叫到。"
            ),
            evidence_refs=(subject,),
            subject_refs=_subjects(project, subject),
            occurred_at=at,
        )

    def resolve_unclaimed(self, task_id: object, *, at: str) -> int:
        return self._resolve_open("work.dispatch.unclaimed", task_ref(task_id), at)

    # -------------------------------------------------------------- lease
    def waiting(self, lease: dict, *, at: str) -> dict:
        question = lease.get("question") or {}
        subject = task_ref(lease["task_id"])
        return self.sink.publish(
            source_event_key=f"waiting:{lease['lease_id']}:{question.get('id')}",
            message_type="work.lease.waiting",
            summary=f"Task #{lease['task_id']} 的执行正在等你回答",
            instruction="打开 Task 查看 Agent 的问题并回答；未回答前执行保持等待。",
            evidence_refs=(subject,),
            subject_refs=_subjects(lease["project"], subject, _lease_ref(lease)),
            occurred_at=at,
        )

    def resolve_waiting(self, lease: dict, *, at: str) -> int:
        return self._resolve_open("work.lease.waiting", _lease_ref(lease), at)

    def blocked(self, lease: dict, *, reason: str, at: str) -> dict | None:
        subject = task_ref(lease["task_id"])
        if self.sink.open_for(message_type="work.lease.blocked", subject_ref=subject):
            return None
        label = _BLOCKED_LABELS.get(reason, "执行已中止")
        return self.sink.publish(
            source_event_key=f"blocked:{lease['lease_id']}",
            message_type="work.lease.blocked",
            summary=f"Task #{lease['task_id']} 的执行已阻塞：{label}",
            instruction="查看 Task 的进展时间线，处理原因后把 Task 移回待办即可重新派发。",
            evidence_refs=(subject,),
            subject_refs=_subjects(lease["project"], subject, _lease_ref(lease)),
            occurred_at=at,
        )

    def resolve_blocked(self, task_id: object, *, at: str) -> int:
        return self._resolve_open("work.lease.blocked", task_ref(task_id), at)

    def completed(self, lease: dict, *, at: str) -> dict:
        subject = task_ref(lease["task_id"])
        return self.sink.publish(
            source_event_key=f"completed:{lease['lease_id']}",
            message_type="work.lease.completed",
            summary=f"Task #{lease['task_id']} 已由 Agent 完成",
            instruction="",
            evidence_refs=(subject,),
            subject_refs=_subjects(lease["project"], subject, _lease_ref(lease)),
            occurred_at=at,
        )


__all__ = ["LeaseMessages", "PRODUCER_ID", "UNASSIGNED_SCOPE_REF"]
