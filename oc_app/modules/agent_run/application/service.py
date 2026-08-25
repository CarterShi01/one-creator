"""AgentRun lifecycle, replay journal, ownership and interactive controls."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..api import AgentRunActor
from ..domain import (
    AgentRunInvalid, AgentRunUnreachable, authorize_target,
    check_id, normalize_event, normalize_status, shape_event, shape_run,
)
from .ports import AgentRuntime


def _journal(*, owner: str | None = None, allowed_projects: tuple[str, ...] = (),
             target: str | None = None, now: float | None = None) -> dict[str, Any]:
    return {
        "events": [], "next_seq": 1, "status": "running", "terminal": False,
        "started": False, "submitted_approvals": set(), "error": None,
        "updated_at": time.time() if now is None else now, "owner": owner,
        "allowed_projects": tuple(allowed_projects), "target": target,
    }


@dataclass(slots=True)
class AgentRunApplication:
    runtime: AgentRuntime
    actor: Callable[[], AgentRunActor]
    replay_limit: int = 4000
    ttl_seconds: int = 3600
    now: Callable[[], float] = time.time
    journals: dict[str, dict[str, Any]] = field(default_factory=dict)
    _lock: threading.RLock = field(default_factory=threading.RLock, init=False, repr=False)
    _condition: threading.Condition = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._condition = threading.Condition(self._lock)

    def _new(self, **values: object) -> dict[str, Any]:
        return _journal(now=self.now(), **values)

    def _sweep(self) -> None:
        cutoff = self.now() - self.ttl_seconds
        with self._lock:
            expired = [run_id for run_id, row in self.journals.items()
                       if row["terminal"] and row["updated_at"] < cutoff]
            for run_id in expired:
                self.journals.pop(run_id, None)

    def _current_actor(self, supplied: AgentRunActor | None) -> AgentRunActor:
        return supplied if supplied is not None else self.actor()

    def _authorise(self, run_id: str, supplied: AgentRunActor | None = None) -> dict[str, Any]:
        stable = check_id(run_id)
        actor = self._current_actor(supplied)
        with self._lock:
            journal = self.journals.get(stable)
            if journal is not None and journal.get("owner"):
                if journal["owner"] != actor.subject:
                    raise PermissionError("Agent Run belongs to another principal")
                return journal

        # The bounded replay journal is process-local. Provider metadata stamped
        # at creation is the durable ownership recovery proof.
        raw = self.runtime.get(stable)
        metadata = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
        owner = str(metadata.get("principal") or "")
        if not owner or owner != actor.subject:
            raise PermissionError("Agent Run ownership cannot be established")
        recovered = self._new(
            owner=owner,
            allowed_projects=tuple(metadata.get("allowed_projects") or ()),
            target=str(metadata.get("action_target_ref") or "") or None,
        )
        recovered["status"] = normalize_status(raw.get("status")) or "running"
        with self._lock:
            return self.journals.setdefault(stable, recovered)

    def append_event(self, run_id: str, raw: object) -> None:
        with self._condition:
            journal = self.journals.setdefault(run_id, self._new())
            event, terminal = normalize_event(raw, run_id, journal["next_seq"])
            journal["next_seq"] += 1
            journal["events"].append(event)
            journal["events"] = journal["events"][-self.replay_limit:]
            transitions = {
                "approval.requested": "awaiting_approval",
                "approval.resolved": "running",
                "clarify.requested": "awaiting_clarify",
                "clarify.resolved": "running",
            }
            if event["type"] in transitions:
                journal["status"] = transitions[event["type"]]
            if terminal:
                journal["status"], journal["terminal"] = terminal, True
            journal["error"], journal["updated_at"] = None, self.now()
            self._condition.notify_all()

    def _pump(self, run_id: str) -> None:
        try:
            for event in self.runtime.events(run_id):
                self.append_event(run_id, event)
            with self._lock:
                ended = self.journals.get(run_id, {}).get("terminal", False)
            if not ended:
                raise EOFError("Agent runtime event stream ended before terminal event")
        except Exception as error:
            with self._condition:
                journal = self.journals.setdefault(run_id, self._new())
                journal["error"] = f"Agent runtime event stream interrupted:{type(error).__name__}"
                journal["updated_at"] = self.now()
                self._condition.notify_all()
        finally:
            with self._condition:
                self.journals.setdefault(run_id, self._new())["updated_at"] = self.now()
                self._condition.notify_all()

    def ensure_pump(self, run_id: str) -> None:
        self._sweep()
        with self._lock:
            journal = self.journals.setdefault(run_id, self._new())
            if journal["started"] or journal["terminal"]:
                return
            journal["started"] = True
        threading.Thread(target=self._pump, args=(run_id,), daemon=True,
                         name=f"oc-app-agent-run-{run_id[-12:]}").start()

    def start(self, message: str, *, session_id: str | None = None,
              action_target_ref: str | None = None,
              actor: AgentRunActor | None = None) -> dict:
        actor = self._current_actor(actor)
        target = authorize_target(action_target_ref, actor)
        allowed = tuple(str(value) for value in actor.allowed_projects)
        metadata = {"principal": actor.subject, "allowed_projects": allowed,
                    **({"action_target_ref": target} if target else {})}
        result = self.runtime.start(message, session_id=session_id, metadata=metadata)
        run_id = result.get("run_id") if isinstance(result, dict) else None
        if run_id:
            run_id = check_id(run_id)
            journal = self._new(owner=actor.subject, allowed_projects=allowed, target=target)
            journal["status"] = normalize_status(result.get("status")) or "running"
            with self._lock:
                self.journals.setdefault(run_id, journal)
            self.ensure_pump(run_id)
        return shape_run(result)

    def observe(self, run_id: str, cursor: str | None = None, *,
                actor: AgentRunActor | None = None) -> dict:
        stable = check_id(run_id)
        try:
            after = int(cursor or 0)
        except (TypeError, ValueError) as error:
            raise AgentRunInvalid("cursor 必须是非负整数") from error
        if after < 0:
            raise AgentRunInvalid("cursor 必须是非负整数")
        self._authorise(stable, actor)
        self.ensure_pump(stable)
        with self._condition:
            journal = self.journals[stable]
            if (not any(item["seq"] > after for item in journal["events"])
                    and not journal["terminal"] and not journal["error"]):
                self._condition.wait(timeout=0.2)
            if not journal["terminal"] and journal["error"] and not journal["events"]:
                raise AgentRunUnreachable(journal["error"])
            events = [item for item in journal["events"] if item["seq"] > after][:500]
            return {"events": [shape_event(item) for item in events],
                    "cursor": str(events[-1]["seq"] if events else after),
                    "status": journal["status"], "truncated": len(events) == 500}

    def status(self, run_id: str, *, actor: AgentRunActor | None = None) -> dict:
        stable = check_id(run_id)
        self._authorise(stable, actor)
        result = self.runtime.get(stable)
        with self._lock:
            journal = self.journals.get(stable)
            if journal and journal["events"]:
                result["last_event_id"] = journal["events"][-1]["event_id"]
                pending = next((item for item in reversed(journal["events"])
                                if item["type"] == "approval.requested"), None)
                resolved = next((item for item in reversed(journal["events"])
                                 if item["type"] == "approval.resolved"), None)
                if pending and (not resolved or resolved["seq"] < pending["seq"]):
                    result["pending_approval_id"] = pending.get("approval_id")
        return shape_run(result)

    def cancel(self, run_id: str, *, actor: AgentRunActor | None = None) -> dict:
        stable = check_id(run_id)
        self._authorise(stable, actor)
        return self.runtime.cancel(stable)

    def approve(self, run_id: str, approval_id: str, choice: str, *,
                actor: AgentRunActor | None = None) -> dict:
        stable, approval = check_id(run_id), check_id(approval_id, "approval_id")
        journal = self._authorise(stable, actor)
        with self._lock:
            pending = next((item for item in reversed(journal["events"])
                            if item["type"] == "approval.requested"), None)
            resolved = next((item for item in reversed(journal["events"])
                             if item["type"] == "approval.resolved"), None)
            if not pending or (resolved and resolved["seq"] > pending["seq"]):
                raise AgentRunInvalid("当前 run 没有待审批请求")
            if pending.get("approval_id") != approval:
                raise AgentRunInvalid("approval_id 不是当前待审批请求")
            if approval in journal["submitted_approvals"]:
                raise AgentRunInvalid("该审批已提交")
            journal["submitted_approvals"].add(approval)
        try:
            return self.runtime.approve(stable, approval, choice)
        except Exception:
            with self._lock:
                journal["submitted_approvals"].discard(approval)
            raise

    def clarify(self, run_id: str, clarify_id: str, response: str, *,
                actor: AgentRunActor | None = None) -> dict:
        stable = check_id(run_id)
        self._authorise(stable, actor)
        return self.runtime.clarify(stable, clarify_id, response)

    def message(self, run_id: str, text: str, mode: str = "steer", *,
                actor: AgentRunActor | None = None) -> dict:
        stable = check_id(run_id)
        self._authorise(stable, actor)
        return self.runtime.message(stable, text, mode)

    def dispatch_schedule(self, job_id: str) -> dict:
        return self.runtime.dispatch_schedule(job_id)

    def schedule_status(self, job_id: str | None = None) -> dict:
        return self.runtime.schedule_status(job_id)


__all__ = ["AgentRunApplication"]
