#!/usr/bin/env python3
"""Team resource draft ledger.

This is the thin review queue between producers (`/learn`, reflux, team-builder,
cockpit) and the team as-code truth source. Producers create drafts; approval
reuses the existing deterministic writers (`learn-skill.py`, `promote-learned.py`,
the declaration writer supplied by app/wiring instead of editing YAML directly here.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from typing import Any

from ports import PortSet


HERE = os.path.dirname(os.path.abspath(__file__))


def _repo_root(start: str) -> str:
    d = start
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, "team")) and os.path.isdir(os.path.join(d, "brain-mcp")):
            return d
        d = os.path.dirname(d)
    return os.path.dirname(os.path.dirname(os.path.dirname(start)))


REPO = _repo_root(HERE)
TEAM = os.path.join(REPO, "team")
if REPO not in sys.path:
    sys.path.append(REPO)
from storage import paths as oc_paths  # noqa: E402

_PORTS = PortSet()


def register_team_upsert(fn):
    _PORTS.configure(team_upsert=fn)


_ID_RE = re.compile(r"^[a-z0-9](?:[a-z0-9._:-]{0,160}[a-z0-9])?$")
_NAME_RE = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_SCOPES = {"resource", "role"}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime())


def _ledger_path(ensure_dir: bool = False) -> str:
    return oc_paths.oc_ledger(".oc-team-drafts.json", ensure_dir=ensure_dir)


def _legacy_candidates_path() -> str:
    return oc_paths.oc_ledger(".oc-candidates.json")


def _legacy_suggestions_path() -> str:
    return oc_paths.oc_ledger(".oc-suggestions.json")


def _load_json(path: str, fallback: Any) -> Any:
    try:
        data = json.load(open(path, encoding="utf-8"))
        return data
    except Exception:  # noqa: BLE001
        return fallback


def _save_items(items: list[dict[str, Any]]) -> None:
    path = _ledger_path(ensure_dir=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _stored_items() -> list[dict[str, Any]]:
    data = _load_json(_ledger_path(), [])
    if isinstance(data, dict):
        data = data.get("drafts") or data.get("items") or []
    return [x for x in data if isinstance(x, dict)]


def _legacy_candidates() -> list[dict[str, Any]]:
    data = _load_json(_legacy_candidates_path(), [])
    out: list[dict[str, Any]] = []
    for e in data if isinstance(data, list) else []:
        if not isinstance(e, dict) or not e.get("skill"):
            continue
        role = str(e.get("role") or "general")
        skill = str(e["skill"])
        out.append({
            "draft_id": f"legacy-candidate:{role}:{skill}",
            "kind": "skill_candidate",
            "status": "pending",
            "source": "reflux_reflect",
            "created_at": e.get("learned_at"),
            "created_by": "hermes",
            "role": role,
            "project": "one-creator",
            "title": f"晋级候选 skill: {skill}",
            "reason": e.get("note") or "Line-B reflux 生成的候选 skill",
            "effect": "批准后把 role profile 里的候选 skill 搬进 team 资源中心。",
            "targets": [{"layer": "resource_registry", "object_ref": f"resource://skill/{skill}"}],
            "legacy": {"type": "candidate", "role": role, "skill": skill, "path": e.get("path")},
        })
    return out


def _legacy_suggestions() -> list[dict[str, Any]]:
    data = _load_json(_legacy_suggestions_path(), [])
    if isinstance(data, dict):
        data = data.get("suggestions") or data.get("items") or []
    out: list[dict[str, Any]] = []
    for e in data if isinstance(data, list) else []:
        if not isinstance(e, dict) or not e.get("id"):
            continue
        sid = str(e["id"])
        out.append({
            "draft_id": f"legacy-suggestion:{sid}",
            "kind": "team_suggestion",
            "status": "pending",
            "source": "team_builder",
            "created_by": "team-builder",
            "project": "one-creator",
            "title": e.get("title") or sid,
            "reason": e.get("reason") or "",
            "effect": e.get("handoff") or "这还是治理建议,批准前应展开成具体 team_resource_draft。",
            "targets": [{"layer": "team_suggestion", "object_ref": str(t)} for t in (e.get("targets") or [])],
            "legacy": {"type": "suggestion", "id": sid, "suggestion": e},
        })
    return out


def list_drafts(status: str | None = "pending", include_legacy: bool = True) -> dict[str, Any]:
    items = _stored_items()
    if include_legacy:
        items += _legacy_candidates() + _legacy_suggestions()
    if status:
        items = [x for x in items if x.get("status", "pending") == status]
    # `/next` 与 cockpit 的 inbox 只需要决策摘要。skill/body 正文可能很长，若 list
    # 直接返回全文，一次收件就会把所有候选灌进 prompt；聚焦单条时再用 get_draft。
    return {"ok": True, "drafts": [_list_view(x) for x in items],
            "count": len(items), "ledger": _ledger_path()}


def get_draft(draft_id: str) -> dict[str, Any]:
    # 详情/apply 必须拿到未裁剪的 body/skill_content，不能复用 list 的 inbox 摘要。
    for d in _stored_items() + _legacy_candidates() + _legacy_suggestions():
        if d.get("draft_id") == draft_id:
            return {"ok": True, "draft": d}
    return {"error": f"team_resource_draft not found: {draft_id}"}


def create_draft(kind: str, title: str, reason: str, effect: str = "",
                 *, name: str | None = None, target_scope: str | None = None,
                 body: str | None = None, skill_content: str | None = None,
                 description: str | None = None, role: str | None = None,
                 hand: str = "*", project_scope: str = "*",
                 division: str = "engineering", source: str = "learn_session",
                 created_by: str = "hand", project: str = "one-creator") -> dict[str, Any]:
    kind = (kind or "").strip()
    if not kind:
        return {"error": "kind required"}
    if name and not _NAME_RE.match(name):
        return {"error": f"name 非法:{name}(须小写连字符)"}
    if target_scope and target_scope not in _SCOPES:
        return {"error": f"target_scope 须是 {sorted(_SCOPES)}"}
    if kind == "skill_candidate" and not (name and skill_content):
        return {"error": "skill_candidate draft 需要 name + skill_content"}
    if kind in {"mcp_candidate", "plugin_candidate", "command_candidate", "hook_candidate",
                "role_candidate", "binding_change", "scope_change", "retirement_candidate"}:
        if not (name and target_scope and body):
            return {"error": f"{kind} draft 需要 name + target_scope + body"}

    stamp = time.strftime("%Y%m%d%H%M%S", time.localtime())
    draft_id = f"trd_{stamp}_{len(_stored_items()) + 1:04d}"
    item: dict[str, Any] = {
        "draft_id": draft_id,
        "kind": kind,
        "status": "pending",
        "source": source,
        "created_at": _now(),
        "created_by": created_by,
        "project": project,
        "role": role,
        "title": title.strip() or name or kind,
        "reason": reason.strip(),
        "effect": effect.strip(),
        "name": name,
        "target_scope": target_scope,
        "body": body,
        "skill_content": skill_content,
        "description": description,
        "labels": {"hand": hand, "project": project_scope, "division": division},
        "targets": _targets(kind, name, target_scope),
        "decision": None,
    }
    items = _stored_items()
    items.append(item)
    _save_items(items)
    _regen_portal()
    return {"ok": True, "draft": _public(item), "ledger": _ledger_path()}


def decide(draft_id: str, decision: str, decided_by: str = "founder", note: str | None = None,
           approval_ref: str | None = None, approval_choice: str | None = None,
           approval_source: str | None = None) -> dict[str, Any]:
    decision = (decision or "").strip().lower()
    if decision not in {"approve", "dismiss", "revise"}:
        return {"error": "decision 须是 approve | dismiss | revise"}
    if decision == "approve":
        return apply_draft(draft_id, decided_by=decided_by, note=note,
                           approval_ref=approval_ref, approval_choice=approval_choice,
                           approval_source=approval_source)
    status = "dismissed" if decision == "dismiss" else "revision_requested"
    return _mark_stored(draft_id, status, decided_by, note)


def apply_draft(draft_id: str, decided_by: str = "founder", note: str | None = None,
                approval_ref: str | None = None, approval_choice: str | None = None,
                approval_source: str | None = None) -> dict[str, Any]:
    found = get_draft(draft_id)
    if "error" in found:
        return found
    draft = found["draft"]
    legacy = draft.get("legacy") or {}
    if legacy.get("type") == "candidate":
        res = _run_promote_legacy(legacy["role"], legacy["skill"])
        if res.get("ok"):
            _regen_portal()
        return {"ok": bool(res.get("ok")), "draft_id": draft_id, "result": res} if res.get("ok") else res
    if legacy.get("type") == "suggestion":
        return {"error": "team_suggestion 不能直接 approve;先展开成具体 team_resource_draft"}

    if draft.get("kind") == "skill_candidate":
        res = _apply_skill(draft)
    elif draft.get("target_scope") in _SCOPES:
        res = _apply_team_entry(draft, approval_ref, approval_choice, approval_source)
    else:
        res = {"error": f"不支持 apply 的 draft kind:{draft.get('kind')}"}
    if "error" in res:
        _mark_stored(draft_id, "failed", decided_by, note, error=res.get("error"))
        return res
    marked = _mark_stored(draft_id, "applied", decided_by, note, applied_result=res)
    _regen_portal()
    return {"ok": True, "draft_id": draft_id, "result": res, "draft": marked.get("draft")}


def dismiss_legacy_suggestion(suggestion_id: str) -> dict[str, Any]:
    path = _legacy_suggestions_path()
    data = _load_json(path, [])
    wrapper = isinstance(data, dict)
    items = data.get("suggestions") or data.get("items") or [] if wrapper else data
    if not isinstance(items, list):
        return {"error": "legacy suggestions ledger shape unsupported"}
    kept = [e for e in items if not (isinstance(e, dict) and e.get("id") == suggestion_id)]
    if len(kept) == len(items):
        return {"error": f"suggestion not found:{suggestion_id}"}
    if wrapper:
        if "suggestions" in data:
            data["suggestions"] = kept
        else:
            data["items"] = kept
        out = data
    else:
        out = kept
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
        f.write("\n")
    _regen_portal()
    return {"ok": True, "removed": suggestion_id}


def _targets(kind: str, name: str | None, target_scope: str | None) -> list[dict[str, str]]:
    if kind == "skill_candidate" and name:
        return [
            {"layer": "resource_body", "path": f"team/core/skills/{name}.md", "object_ref": f"skill://{name}"},
            {"layer": "resource_registry", "path": "team/core/catalog.yaml", "object_ref": f"resource://skill/{name}"},
        ]
    if target_scope == "resource" and name:
        return [{"layer": "resource_registry", "path": "team/core/catalog.yaml", "object_ref": f"resource://{name}"}]
    if target_scope == "role" and name:
        return [{"layer": "role_registry", "path": "team/core/roster.yaml", "object_ref": f"role://{name}"}]
    return []


def _public(item: dict[str, Any]) -> dict[str, Any]:
    out = dict(item)
    if out.get("skill_content"):
        out["skill_content_preview"] = str(out["skill_content"])[:1200]
        out.pop("skill_content", None)
    return out


def _list_view(item: dict[str, Any]) -> dict[str, Any]:
    """Decision-inbox projection: metadata + bounded previews, never full draft bodies."""
    out = _public(item)
    if out.get("body"):
        out["body_preview"] = str(out["body"])[:1200]
        out.pop("body", None)
    legacy = out.get("legacy")
    if isinstance(legacy, dict) and legacy.get("suggestion") is not None:
        # The top-level title/reason/effect/targets already form the inbox item. Keep only
        # the legacy locator here; get_draft returns the full suggestion when focused.
        out["legacy"] = {k: v for k, v in legacy.items() if k != "suggestion"}
    return out


def _mark_stored(draft_id: str, status: str, decided_by: str, note: str | None,
                 error: str | None = None, applied_result: dict[str, Any] | None = None) -> dict[str, Any]:
    items = _stored_items()
    for item in items:
        if item.get("draft_id") == draft_id:
            item["status"] = status
            item["decision"] = {
                "by": decided_by,
                "at": _now(),
                "note": note,
                "status": status,
                **({"error": error} if error else {}),
                **({"result": applied_result} if applied_result else {}),
            }
            _save_items(items)
            return {"ok": True, "draft": _public(item)}
    return {"error": f"stored draft not found:{draft_id}"}


def _apply_skill(draft: dict[str, Any]) -> dict[str, Any]:
    name = draft.get("name")
    content = draft.get("skill_content")
    labels = draft.get("labels") or {}
    if not name or not content:
        return {"error": "skill draft 缺 name/skill_content"}
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as tf:
        tf.write(str(content))
        path = tf.name
    try:
        cmd = [
            sys.executable, os.path.join(HERE, "learn-skill.py"),
            "--name", str(name),
            "--content-file", path,
            "--desc", str(draft.get("description") or draft.get("title") or name),
            "--hand", str(labels.get("hand") or "*"),
            "--project", str(labels.get("project") or "*"),
            "--division", str(labels.get("division") or "engineering"),
            "--from", "session",
            "--ack", str(name),
            "--ack-quote", f"确认升级 {name} via team_resource_draft {draft.get('draft_id')}",
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    return _json_result(r)


def _apply_team_entry(draft: dict[str, Any], approval_ref: str | None = None,
                      approval_choice: str | None = None,
                      approval_source: str | None = None) -> dict[str, Any]:
    team_upsert = _PORTS.get("team_upsert")
    if team_upsert is None:
        return {"error": "team declaration writer 未注入"}
    kwargs: dict[str, Any] = {"intent_id": f"team-draft:{draft['draft_id']}"}
    if approval_ref or approval_choice or approval_source:
        kwargs.update({
            "approval_ref": approval_ref,
            "approval_choice": approval_choice,
            "approval_source": approval_source,
        })
    return team_upsert(draft["target_scope"], draft["name"], draft["body"], **kwargs)


def _run_promote_legacy(role: str, skill: str) -> dict[str, Any]:
    cmd = [sys.executable, os.path.join(HERE, "promote-learned.py"), "--role", role, "--skill", skill]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    return _json_result(r)


def _json_result(r: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    try:
        data = json.loads(r.stdout or "{}")
    except Exception:  # noqa: BLE001
        data = {"error": (r.stderr or r.stdout or "")[-800:]}
    if r.returncode != 0 and "error" not in data:
        data["error"] = (r.stderr or r.stdout or f"exit {r.returncode}")[-800:]
    return data


def _regen_portal() -> None:
    try:
        subprocess.run([sys.executable, os.path.join(TEAM, "ops", "views", "gen_portal.py")],
                       capture_output=True, timeout=60)
    except Exception:  # noqa: BLE001
        pass
