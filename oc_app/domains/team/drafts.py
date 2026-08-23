"""Native pending-review aggregate for Team declaration proposals."""
from __future__ import annotations

import json
import re
import secrets
from datetime import datetime, timezone

import yaml
from contexture import Tool
from storage.api import root

_NAME = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_SCOPES = frozenset(("role", "resource"))

def _path(): return root(required=True) / "system" / "team-drafts.json"
def _now(): return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
def _load():
    path = _path()
    if not path.is_file(): return []
    value = json.loads(path.read_text(encoding="utf-8"))
    return value if isinstance(value, list) else []
def _save(rows):
    path = _path(); path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp"); temp.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"); temp.replace(path)
def _public(row, detail=False):
    value = dict(row)
    if not detail and value.get("body"):
        value["body_preview"] = str(value.pop("body"))[:1200]
    return value

def create(*, kind, title, reason, name, target_scope, body, source, created_by, project="one-creator", effect=""):
    if not _NAME.fullmatch(str(name or "")): raise ValueError("invalid draft name")
    if target_scope not in _SCOPES: raise ValueError("target_scope must be role or resource")
    if not str(body or "").strip(): raise ValueError("draft body required")
    row = {"draft_id": "trd_" + secrets.token_hex(10), "kind": str(kind), "status": "pending", "title": str(title or name),
           "reason": str(reason or ""), "effect": str(effect or ""), "name": name, "target_scope": target_scope,
           "body": str(body), "source": str(source or "cockpit"), "created_by": str(created_by), "project": str(project), "created_at": _now(), "decision": None}
    rows = _load(); rows.append(row); _save(rows)
    return {"ok": True, "draft": _public(row)}

def list_(status="pending"):
    rows = [row for row in _load() if not status or row.get("status") == status]
    return {"ok": True, "count": len(rows), "drafts": [_public(row) for row in rows]}
def get(draft_id):
    for row in _load():
        if row.get("draft_id") == draft_id: return {"ok": True, "draft": _public(row, True)}
    return {"ok": False, "error": "not_found"}
def decide(*, draft_id, decision, decided_by, founder, note=None):
    """Record the founder's verdict on one proposal.

    Approval no longer applies the change here. A profile is a class under
    `profiles/` and a skill is a class under `skills/`, so applying an approved
    proposal is a code change that goes through review like any other — which is
    what "approved" now means, and the draft says so rather than reporting a
    write that did not happen.
    """
    if not founder:
        raise PermissionError("founder role is required")
    if decision not in {"approve", "dismiss", "revise"}:
        raise ValueError("invalid decision")
    rows = _load()
    row = next((item for item in rows if item.get("draft_id") == draft_id), None)
    if row is None:
        return {"ok": False, "error": "not_found"}
    if row.get("status") != "pending":
        return {"ok": False, "error": "not_pending"}

    status = {"approve": "approved", "dismiss": "dismissed",
              "revise": "revision_requested"}[decision]
    result = None
    if decision == "approve":
        body = yaml.safe_load(row["body"])
        if not isinstance(body, dict):
            raise ValueError("Team draft body must be a YAML mapping")
        target = "profiles" if row["target_scope"] == "role" else "skills"
        result = {
            "applies_to": f"oc_app/domains/team/{target}/",
            "next_step": (
                f"Write the approved {row['target_scope']} as a class under "
                f"{target}/ and open a pull request. The declaration is code; "
                "approving a proposal authorises the change, it does not make it."
            ),
        }
    row["status"] = status
    row["decision"] = {"by": decided_by, "at": _now(), "note": note,
                       "status": status, "result": result}
    _save(rows)
    return {"ok": True, "draft_id": draft_id, "result": result, "draft": _public(row)}


# ── Tools ────────────────────────────────────────────────────────────────────
class CreateDraft(Tool):
    def __init__(self) -> None:
        super().__init__(name="create-draft",
                         description="提一个 Team 声明变更的提案，交创始人过目。")

    async def invoke(self, kind: str, title: str, reason: str, name: str,
                     target_scope: str, body: str, effect: str = "",
                     project: str = "one-creator") -> dict:
        return create(kind=kind, title=title, reason=reason, name=name,
                      target_scope=target_scope, body=body, effect=effect,
                      source="cockpit", created_by=self.channels.caller().principal_id,
                      project=project)


class ListDrafts(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-drafts", read_only=True,
                         description="按状态列出 Team 声明提案。")

    async def invoke(self, status: str = "pending") -> dict:
        return list_(status=status)


class GetDraft(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-draft", read_only=True,
                         description="读一个提案的完整正文。")

    async def invoke(self, draft_id: str) -> dict:
        return get(draft_id)


class DecideDraft(Tool):
    def __init__(self) -> None:
        super().__init__(name="decide-draft",
                         description="创始人批准、驳回或要求修改一个提案。批准授权变更，落地仍走 PR。")

    async def invoke(self, draft_id: str, decision: str, note: str | None = None) -> dict:
        caller = self.channels.caller()
        return decide(draft_id=draft_id, decision=decision,
                      decided_by=caller.principal_id, founder=caller.founder, note=note)


__all__ = ["CreateDraft", "DecideDraft", "GetDraft", "ListDrafts",
           "create", "decide", "get", "list_"]
