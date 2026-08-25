"""Pure Conversation creation, anchor, turn and public-projection rules."""

import re

ANCHORS = frozenset({"project", "workitem", "goal", "area", "idea"})
SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
MAX_TURNS = 100


def owner_ref(principal: str) -> str:
    return principal if principal.startswith("principal://") else f"principal://{principal}"


def normalize_anchor(value):
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("anchor must be an object")
    kind, slug = value.get("kind"), value.get("slug")
    if kind not in ANCHORS or not isinstance(slug, str) or not SLUG.match(slug):
        raise ValueError("anchor kind or slug is invalid")
    result = {"kind": kind, "slug": slug.strip()}
    if isinstance(value.get("label"), str) and value["label"].strip():
        result["label"] = value["label"].strip()[:80]
    return result


def new_conversation(identifier: str, principal: str, runtime: str, anchor, stamp: str) -> dict:
    if runtime not in {"panel", "hermes"}:
        raise ValueError("runtime must be panel or hermes")
    row = {"schema_version": 1, "id": identifier, "hermes_session_id": None,
           "runtime": runtime, "preview": "", "created_at": stamp, "updated_at": stamp,
           "flow_ids": [], "turns": [], "owner": principal}
    checked = normalize_anchor(anchor)
    if checked:
        row["anchor"] = checked
    return row


def append_turn(value: dict, question: str, run_id: str, flow_id: str | None,
                stamp: str) -> dict:
    text = str(question or "").strip()
    if not text or len(text) > 2000 or not str(run_id or "").strip():
        raise ValueError("question and run_id are required")
    updated = dict(value)
    turn = {"question": text, "run_id": str(run_id), "at": stamp}
    if flow_id:
        turn["flow_id"] = str(flow_id)[:128]
    updated["turns"] = list(updated.get("turns") or [])[-(MAX_TURNS - 1):] + [turn]
    if not updated.get("preview"):
        compact = " ".join(text.split())
        updated["preview"] = compact[:60] + ("…" if len(compact) > 60 else "")
    if flow_id and flow_id not in updated.get("flow_ids", []):
        updated["flow_ids"] = list(updated.get("flow_ids") or []) + [str(flow_id)[:128]]
    updated["updated_at"] = stamp
    return updated


def public(value: dict) -> dict:
    return {key: item for key, item in value.items() if key != "owner"}


def summary(value: dict) -> dict:
    return {key: item for key, item in value.items() if key not in {"owner", "turns"}}


__all__ = ["append_turn", "new_conversation", "normalize_anchor", "owner_ref", "public", "summary"]
