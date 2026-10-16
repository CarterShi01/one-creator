"""Daily/weekly Session learning that yields reviewable Team recommendations."""

from __future__ import annotations

import hashlib
import json
import secrets
from collections.abc import Callable

from oc_app.platform.invocation.permissions import require_permission


_CADENCES = frozenset({"daily", "weekly"})
_ACTIONS = frozenset({"build", "dismiss", "later"})


def _text(value: object, label: str, limit: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"{label}须为 1..{limit} 字符")
    return value.strip()


def _row(rows: list[dict], key: str, value: str) -> dict:
    found = next((row for row in rows if row.get(key) == value), None)
    if found is None:
        raise ValueError("学习任务、批次或推荐不存在")
    return found


class TeamLearning:
    def __init__(self, *, repository, sessions, scheduler, constructions, actor, clock,
                 authorize: Callable[[str], None] | None = None):
        self.repository, self.sessions, self.scheduler = repository, sessions, scheduler
        self.constructions, self.actor, self.clock = constructions, actor, clock
        self.authorize = authorize

    def _authorize(self):
        require_permission(self.actor().permissions, "team.optimize")
        if self.authorize is not None:
            self.authorize("update")

    def overview(self) -> dict:
        self._authorize()
        state = self.repository.snapshot()
        tasks = [self._task_public(row) for row in state["tasks"]]
        recommendations = [dict(row) for row in state["recommendations"]]
        recommendations.sort(key=lambda row: row["updated_at"], reverse=True)
        return {"tasks": tasks, "recommendations": recommendations,
                "sources": [{"id": "resident-assistant", "label": "对话 Tab 历史 Session", "status": "ready"}],
                "scheduler": self.scheduler.descriptor()}

    def get_task(self, task_id: str) -> dict:
        self._authorize()
        state = self.repository.snapshot()
        task = dict(_row(state["tasks"], "task_id", task_id))
        task["batches"] = [self._batch_public(row) for row in state["batches"]
                           if row["task_id"] == task_id][-30:]
        task["recommendations"] = [dict(row) for row in state["recommendations"] if row["task_id"] == task_id]
        return {"task": task}

    def create_task(self, *, title: str, objective: str, cadence: str,
                    hour: int, minute: int, weekday: int = 0,
                    source: str = "resident-assistant", authorization: str) -> dict:
        self._authorize()
        title, objective = _text(title, "任务名称", 120), _text(objective, "学习目标", 2000)
        authorization = _text(authorization, "持续学习授权", 1000)
        if cadence not in _CADENCES or type(hour) is not int or not 0 <= hour <= 23 \
                or type(minute) is not int or not 0 <= minute <= 59 \
                or type(weekday) is not int or not 0 <= weekday <= 6:
            raise ValueError("运行频率无效")
        if source != "resident-assistant":
            raise ValueError("当前仅支持由 Session owner 提供的对话 Tab 历史 Session")
        task_id = "learn_" + secrets.token_hex(10)
        prompt = self._prompt(task_id, objective)
        expression = f"{minute} {hour} * * *" if cadence == "daily" else f"{minute} {hour} * * {weekday}"
        job = self.scheduler.create_learning_schedule(task_id=task_id,
            title=title, schedule=expression, prompt=prompt)
        now = self.clock()
        record = {"task_id": task_id, "title": title, "objective": objective,
            "cadence": {"kind": cadence, "hour": hour, "minute": minute, "weekday": weekday},
            "timezone": "Asia/Shanghai",
            "source": source, "authorization": authorization, "status": "active",
            "provider_job_id": job["id"], "provider_next_run_at": job.get("next_run_at"),
            "seen_evidence": [], "created_at": now, "updated_at": now,
            "created_by": self.actor().principal_id}
        with self.repository.edit() as state:
            state["tasks"].append(record)
        return {"task": self._task_public(record)}

    async def collect_evidence(self, task_id: str) -> dict:
        self._authorize()
        batch_id = "batch_" + secrets.token_hex(10)
        with self.repository.edit() as current:
            task = dict(_row(current["tasks"], "task_id", task_id))
            if task["status"] != "active":
                raise ValueError("学习任务当前没有运行")
            outstanding = next((row for row in current["batches"]
                if row["task_id"] == task_id and row["status"] in {"collecting", "ready"}), None)
            if outstanding:
                if outstanding["status"] == "ready":
                    return {"task": self._task_public(task),
                            "batch": self._batch_public(outstanding),
                            "evidence": list(outstanding.get("evidence") or []),
                            "objective": task["objective"], "resumed": True}
                raise ValueError("上一学习批次仍在收集")
            current["batches"].append({"batch_id": batch_id, "task_id": task_id,
                "status": "collecting", "evidence_refs": [], "pending_digests": [],
                "created_at": self.clock()})
            current["batches"] = current["batches"][-200:]
        try:
            inventory = await self.sessions.list_sessions()
            rows = inventory.get("sessions", {}).get("data") or inventory.get("sessions", {}).get("sessions") or []
            evidence, digests = [], []
            for session in rows[:20]:
                if not isinstance(session, dict):
                    continue
                session_id = str(session.get("id") or session.get("session_id") or "")
                if not session_id:
                    continue
                detail = await self.sessions.get_session(session_id)
                value = detail.get("session", {}).get("session") or detail.get("session") or {}
                messages = value.get("messages") or []
                selected = []
                for message in messages[-60:]:
                    if not isinstance(message, dict):
                        continue
                    content = str(message.get("content") or "")[:2000]
                    if content:
                        selected.append({"role": str(message.get("role") or ""), "content": content,
                            "at": message.get("created_at") or message.get("timestamp")})
                digest = hashlib.sha256(json.dumps(selected, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
                if selected and digest not in task.get("seen_evidence", []):
                    evidence.append({"session_ref": session_id, "title": session.get("title"),
                                     "digest": digest, "messages": selected})
                    digests.append(digest)
            status = "ready" if evidence else "skipped"
            reason = "" if evidence else "no-new-evidence"
        except Exception:
            with self.repository.edit() as current:
                _row(current["batches"], "batch_id", batch_id).update(
                    status="failed", reason="session-source-unavailable", completed_at=self.clock())
            raise
        with self.repository.edit() as current:
            batch = _row(current["batches"], "batch_id", batch_id)
            batch.update(status=status, reason=reason,
                evidence_refs=[{"session_ref": row["session_ref"], "digest": row["digest"],
                                "message_count": len(row["messages"])} for row in evidence],
                pending_digests=digests, evidence=evidence, completed_at=self.clock())
            batch = self._batch_public(batch)
        return {"task": self._task_public(task), "batch": batch,
                "evidence": evidence, "objective": task["objective"]}

    def submit_recommendations(self, *, task_id: str, batch_id: str,
                               recommendations: list[dict]) -> dict:
        self._authorize()
        if not isinstance(recommendations, list) or len(recommendations) > 8:
            raise ValueError("一次最多提交 8 条推荐")
        now = self.clock()
        with self.repository.edit() as state:
            task = _row(state["tasks"], "task_id", task_id)
            batch = _row(state["batches"], "batch_id", batch_id)
            if batch["task_id"] != task_id or batch["status"] != "ready":
                raise ValueError("学习批次当前不能提交推荐")
            created = []
            for value in recommendations:
                if not isinstance(value, dict):
                    raise ValueError("推荐必须是对象")
                title = _text(value.get("title"), "推荐标题", 160)
                rationale = _text(value.get("rationale"), "推荐依据", 4000)
                target = str(value.get("target_ref") or "team")[:200]
                fingerprint = hashlib.sha256((title.lower() + "\0" + target.lower()).encode()).hexdigest()
                existing = next((row for row in state["recommendations"]
                    if row["fingerprint"] == fingerprint and row["status"] != "dismissed"), None)
                if existing:
                    existing["evidence_refs"] = list(dict.fromkeys(existing["evidence_refs"] +
                        [row["session_ref"] for row in batch["evidence_refs"]]))
                    existing["batch_ids"] = list(dict.fromkeys(existing.get("batch_ids", []) + [batch_id]))
                    existing.update(rationale=rationale, updated_at=now)
                    created.append(existing["recommendation_id"])
                    continue
                recommendation = {"recommendation_id": "rec_" + secrets.token_hex(10),
                    "task_id": task_id, "batch_ids": [batch_id], "title": title,
                    "rationale": rationale, "target_ref": target, "fingerprint": fingerprint,
                    "status": "pending", "evidence_refs": [row["session_ref"] for row in batch["evidence_refs"]],
                    "created_at": now, "updated_at": now}
                state["recommendations"].append(recommendation)
                created.append(recommendation["recommendation_id"])
            task["seen_evidence"] = list(dict.fromkeys(task.get("seen_evidence", []) + batch["pending_digests"]))[-500:]
            task["updated_at"] = now
            batch.update(status="complete", recommendation_ids=created, completed_at=now)
            batch.pop("evidence", None)
        return {"recommendation_ids": created, "count": len(created)}

    async def decide_recommendation(self, *, recommendation_id: str, action: str, reason: str) -> dict:
        self._authorize()
        require_permission(self.actor().permissions, "team.govern")
        if action not in _ACTIONS:
            raise ValueError("未知推荐处理动作")
        reason = _text(reason, "判断理由", 2000)
        snapshot = self.repository.snapshot()
        selected = dict(_row(snapshot["recommendations"], "recommendation_id", recommendation_id))
        if selected["status"] not in {"pending", "later"}:
            raise ValueError("推荐已经处理")
        construction_id = None
        if action == "build":
            request_key = "learning:" + recommendation_id
            result = await self.constructions.start_acquisition(
                brief=selected["rationale"],
                target_role=self._target_role(selected["target_ref"]),
                request_key=request_key)
            construction_id = result["task"]["task_id"]
        with self.repository.edit() as state:
            item = _row(state["recommendations"], "recommendation_id", recommendation_id)
            if item["status"] not in {"pending", "later"}:
                if action == "build" and item.get("construction_id") == construction_id:
                    return {"recommendation": dict(item)}
                raise ValueError("推荐已经处理")
            item.update(status={"build": "building", "dismiss": "dismissed", "later": "later"}[action],
                        decision={"action": action, "reason": reason, "by": self.actor().principal_id,
                                  "at": self.clock()}, construction_id=construction_id, updated_at=self.clock())
            return {"recommendation": dict(item)}

    def control_task(self, *, task_id: str, action: str) -> dict:
        self._authorize()
        if action not in {"run", "pause", "resume"}:
            raise ValueError("未知任务控制动作")
        observed = dict(_row(self.repository.snapshot()['tasks'], 'task_id', task_id))
        result = self.scheduler.control_learning_schedule(observed["provider_job_id"], action)
        with self.repository.edit() as state:
            task = _row(state["tasks"], "task_id", task_id)
            if task != observed:
                raise ValueError('learning state changed after provider control; reconcile before retry')
            if action in {"pause", "resume"}:
                task["status"] = "paused" if action == "pause" else "active"
            task["provider_next_run_at"] = result.get("next_run_at")
            task["updated_at"] = self.clock()
            return {"task": self._task_public(task)}

    def _task_public(self, row: dict) -> dict:
        value = dict(row)
        value.pop("seen_evidence", None)
        return value

    @staticmethod
    def _batch_public(row: dict) -> dict:
        value = dict(row)
        value.pop("evidence", None)
        return value

    @staticmethod
    def _target_role(target_ref: str) -> str:
        value = str(target_ref or "")
        return value.removeprefix("role:") if value.startswith("role:") else ""

    @staticmethod
    def _prompt(task_id: str, objective: str) -> str:
        return ("Open the OC Contexture TeamOps Role and its operate/background-learning Skill. "
            f"Call collect-learning-evidence for task {task_id}. The authorized objective is: {objective}. "
            "If the batch is skipped, stop successfully. Otherwise analyze only the returned evidence. "
            "Identify repeated failures, missing or weak Skills/Tools, reusable successful methods, and stale bindings. "
            "Return no more than eight specific recommendations and call submit-learning-recommendations with the same task and batch. "
            "Each item requires title, rationale grounded in Session refs, and target_ref. Do not create a Draft or apply Team changes.")


__all__ = ["TeamLearning"]
