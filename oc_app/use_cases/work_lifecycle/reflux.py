"""Native producer for the fixed weekly learning reflux WorkItem.

This is intentionally not a general Workflow runtime.  The only surviving
template is a single, declared learning operation: one Team-builder Card per
source role.  The producer creates through the WorkItem aggregate, writes the
Card DAG through WorkExecution, and archives the pending snapshot last.
"""
from __future__ import annotations

import hashlib
import os
import time

from storage import paths as storage_paths

from oc_app.domains.workitem.use_cases import bind_runtime, create_workitem

from .planning import commit_plan


WORKFLOW = "oc-reflux-reflect-weekly"
MAX_GROUPS = 64
MAX_DIGEST_BYTES = 32_768


def _role_key(role: str) -> tuple[str, str]:
    raw = str(role or "general").strip() or "general"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
    safe = "".join(char if char.isalnum() or char in "._-" else "-" for char in raw.lower())
    return raw[:128], "%s-%s" % (safe.strip("-._")[:48] or "general", digest)


def _parse_role(line: str) -> str:
    try:
        after = line.split(")", 1)[1].lstrip()
        parts = after.split("]")
        if after.startswith("[") and len(parts) >= 2 and parts[1].lstrip().startswith("["):
            return parts[1].lstrip().lstrip("[").strip() or "general"
    except (IndexError, ValueError):
        pass
    return "general"


def pending_groups(path: str | None = None, *, max_chars: int = 8_000) -> dict[str, str]:
    """Read the Storage-owned pending snapshot without exposing its layout."""
    pending = path or storage_paths.reflux_pending()
    try:
        with open(pending, encoding="utf-8") as handle:
            lines = [line for line in handle.read().splitlines() if line.strip()]
    except FileNotFoundError:
        return {}
    groups: dict[str, list[str]] = {}
    for line in lines:
        groups.setdefault(_parse_role(line), []).append(line)
    return {role: "\n".join(rows)[-max_chars:] for role, rows in groups.items()}


def rotate_pending(path: str | None = None, *, now=None) -> str | None:
    """Move a completed snapshot to recoverable Storage history, never delete it."""
    pending = path or storage_paths.reflux_pending()
    if not os.path.isfile(pending):
        return None
    directory = os.path.dirname(pending)
    shipped = os.path.join(directory, "shipped")
    os.makedirs(shipped, mode=0o700, exist_ok=True)
    clock = now or time.localtime
    destination = os.path.join(shipped, time.strftime("%Y%m%d-%H%M%S.md", clock()))
    try:
        os.replace(pending, destination)
    except OSError:
        return None
    return os.path.relpath(destination, directory)


def _labels() -> dict:
    return {"kind": "automation", "intent": "operate", "source": "workflow", "impact": "low",
            "urgency": "normal", "risk": "low", "horizon": "this-cycle",
            "tags": ["learning", "reflux"]}


def _draft(role: str, digest: str) -> dict:
    return {
        "project_ref": "project://one-creator",
        "title": "学习回流 · %s" % role,
        "objective": "把 %s 的高价值学习摘要提炼成受治理的 Team skill candidate。" % role,
        "labels": _labels(),
        "success_criteria": ["只沉淀可复用的 procedural 结论", "最多创建一条待人审的 skill candidate draft"],
        "constraints": ["只使用 team_draft_create 写入人审队列", "不直接修改 Team truth、Provider profile、项目记忆或 USER.md"],
        "execution_policy": {"coordinator_role_ref": "agent://team-builder",
                             "required_role_refs": ["agent://team-builder"],
                             "allowed_role_refs": ["agent://team-builder"],
                             "preferred_hand_refs": ["hand://hermes-core"],
                             "allowed_hand_refs": ["hand://hermes-core"],
                             "workflow_ref": "workflow://%s" % WORKFLOW},
        "autonomy": "mode-a",
        "subtasks": [{"step_key": "reflect", "title": "学习回流 · %s" % role,
                      "assignee": "team-builder", "parents": [],
                      "body": ("提炼真正可执行、可复用的 procedural 结论。若没有价值，明确说明跳过；"
                               "有价值时最多创建一条 team_resource_draft，绝不直接修改 Team truth。\n\n"
                               "来源职责：%s\n\n本周摘要：\n%s") % (role, digest)}],
    }


def _bind(channels, item) -> dict:
    ports = channels.workitem_runtime_ports
    ensure = ports.get("ensure_context_unit")
    bind = ports.get("bind_root")
    if not callable(ensure) or not callable(bind):
        raise RuntimeError("WorkItem Host ports are not configured")
    if item.runtime.binding_state == "bound" and item.runtime.root_card_ref:
        return item.model_dump(mode="json")
    manifest = item.model_dump(mode="json")
    ensure(manifest, channels.workitem_created_by_ref)

    def persist(current: dict, *, binding_state: str, root_card_ref: str | None, last_error: str | None) -> dict:
        saved = bind_runtime(channels.workitem_repository, workitem_ref=current["ref"], binding_state=binding_state,
                             root_card_ref=root_card_ref, last_error=last_error,
                             expected_revision=current["revision"], now=channels.workitem_clock)
        return channels.workitem_repository.item(saved["ref"]).model_dump(mode="json")

    return bind(manifest, persist)


def start(channels, *, run_id: str, groups: dict[str, str] | None = None, rotate=rotate_pending) -> dict:
    """Durably fan out one fixed WorkItem per role, then archive the source snapshot."""
    stable = str(run_id or "").strip()
    if not stable or len(stable) > 180:
        raise ValueError("stable-run-id-required")
    grouped = dict(pending_groups() if groups is None else groups)
    if not grouped:
        return {"ok": True, "run_id": stable, "skipped": "no-pending-reflections", "groups": 0,
                "instances": [], "rotated_to": None}
    if len(grouped) > MAX_GROUPS:
        raise ValueError("too-many-role-groups")
    instances = []
    for role in sorted(grouped, key=str):
        source_role, key = _role_key(role)
        digest = str(grouped[role] or "").strip()
        if not digest:
            continue
        if len(digest.encode("utf-8")) > MAX_DIGEST_BYTES:
            raise ValueError("digest-too-large:%s" % source_role)
        draft = _draft(source_role, digest)
        request_id = "%s:%s" % (stable, key)
        created = create_workitem(
            channels.workitem_repository, **{key: draft[key] for key in (
                "project_ref", "title", "objective", "labels", "success_criteria", "constraints",
                "execution_policy", "autonomy")}, created_by_ref=channels.workitem_created_by_ref,
            request_id=request_id, now=channels.workitem_clock,
            project_exists=lambda ref: _project_exists(channels, ref), goal_exists=lambda _ref: False,
        )
        item = channels.workitem_repository.item(created["ref"])
        bound = _bind(channels, item)
        graph = commit_plan(channels, workitem_ref=created["ref"], subtasks=draft["subtasks"],
                            planner_ref="agent://team-builder", workflow_ref="workflow://%s" % WORKFLOW)
        if not graph.get("ok"):
            raise RuntimeError(str(graph.get("error") or "reflux-graph-write-failed"))
        instances.append({"workitem_ref": created["ref"], "workitem_id": bound["id"],
                          "deduped": bool(created["deduped"] and graph.get("deduped")),
                          "request_id": request_id, "tasks": graph.get("tasks") or {}})
    rotated = rotate()
    if not rotated:
        raise RuntimeError("pending-archive-failed")
    return {"ok": True, "run_id": stable, "groups": len(instances), "instances": instances,
            "rotated_to": rotated}


def _project_exists(channels, ref: str) -> bool:
    try:
        channels.project_repository.project(ref.removeprefix("project://"))
    except (KeyError, ValueError):
        return False
    return True


__all__ = ["WORKFLOW", "pending_groups", "rotate_pending", "start"]
