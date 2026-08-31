"""Team Ops invariants shared by every inbound adapter."""

from __future__ import annotations

import re


_NAME = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_TASK_SPLITS = frozenset({"train", "val", "test"})


def resource_name(value: object, *, label: str = "name") -> str:
    name = str(value or "").strip()
    if not _NAME.fullmatch(name):
        raise ValueError(f"invalid {label}")
    return name


def reviewed_taskset(*, skill: object, tasks: object, reviewed: object) -> tuple[str, list[dict]]:
    """Validate the deliberately narrow SkillOpt evidence ingress."""
    skill_name = resource_name(skill, label="skill name")
    if reviewed is not True:
        raise ValueError("SkillOpt taskset must be explicitly reviewed")
    if not isinstance(tasks, list) or not tasks or len(tasks) > 200:
        raise ValueError("tasks must contain 1..200 reviewed records")
    normalized: list[dict] = []
    seen: set[str] = set()
    for index, raw in enumerate(tasks):
        if not isinstance(raw, dict):
            raise ValueError(f"task {index} must be an object")
        task_id = str(raw.get("id") or "").strip()
        intent = str(raw.get("intent") or "").strip()
        if not task_id or len(task_id) > 160 or task_id in seen:
            raise ValueError(f"task {index} has an invalid or duplicate id")
        if not intent or len(intent) > 20_000:
            raise ValueError(f"task {task_id} has invalid intent")
        split = str(raw.get("split") or "train")
        if split not in _TASK_SPLITS:
            raise ValueError(f"task {task_id} has invalid split")
        row = dict(raw)
        row.update({"id": task_id, "intent": intent, "split": split})
        row.setdefault("project", "one-creator-team")
        row.setdefault("outcome", "unknown")
        row.setdefault("reference_kind", "rubric" if row.get("rubric") else "reference")
        row.setdefault("reference", str(row.get("rubric") or ""))
        row.setdefault("judge", {})
        row.setdefault("tags", [skill_name])
        row.setdefault("source_sessions", [])
        row.setdefault("skill_hint", skill_name)
        normalized.append(row)
        seen.add(task_id)
    return skill_name, normalized


def daily_time(hour: object, minute: object) -> tuple[int, int]:
    if type(hour) is not int or not 0 <= hour <= 23:
        raise ValueError("hour must be an integer from 0 through 23")
    if type(minute) is not int or not 0 <= minute <= 59:
        raise ValueError("minute must be an integer from 0 through 59")
    return hour, minute


__all__ = ["daily_time", "resource_name", "reviewed_taskset"]
