"""WorkItem model constants and pure derived views."""

import datetime
import re


CREATE_FIELDS = frozenset((
    "title", "objective", "project_ref", "goal_refs", "success_criteria",
    "constraints", "labels", "execution_policy", "autonomy",
    "ask",
))
# `UPDATE_FIELDS` was removed: the source of truth for the writable-field surface
# is now `workitem.manager.workitem_update`'s `@write(fields=)` decorator — a field
# that isn't listed there can't even reach the method signature, which is a stronger
# guarantee than checking a whitelist at runtime.
LEDGER_ENTRY_FIELDS = frozenset(("ref", "verdict", "one_line", "evidence_ref", "card_ref"))
LEDGER_IDENTITY = ("ref", "verdict", "one_line", "card_ref")
CONCERN_SOURCES = (
    ("success", "success_criteria", None),
    ("constraint", "constraints", None),
    ("premise", "premises", "ask"),
    ("not_this", "not_this", "ask"),
)
_SLUG_PART = re.compile(r"[^a-z0-9]+")


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def title_slug(value):
    slug = _SLUG_PART.sub("-", str(value or "").lower()).strip("-")
    return (slug[:48].strip("-") or "workitem")


def ledger_key(entry):
    return tuple(entry.get(name) for name in LEDGER_IDENTITY)


def open_concerns(manifest):
    out = []
    for index, entry in enumerate(manifest.get("ledger") or []):
        if entry.get("verdict") == "broken" and not entry.get("acked"):
            out.append({"index": index, **{k: entry.get(k) for k in
                                           ("ref", "one_line", "evidence_ref", "card_ref", "at")}})
    return out


def concern_table(manifest):
    latest = {}
    appeared = []
    for entry in manifest.get("ledger") or []:
        ref = entry.get("ref")
        if ref == "new":
            appeared.append(entry)
            continue
        previous = latest.get(ref)
        if previous is None or str(entry.get("at") or "") >= str(previous.get("at") or ""):
            latest[ref] = entry
    rows = []
    for prefix, field, container in CONCERN_SOURCES:
        holder = manifest.get(container) if container else manifest
        if not isinstance(holder, dict):
            continue
        for index, text in enumerate(holder.get(field) or []):
            ref = "%s:%d" % (prefix, index)
            entry = latest.get(ref)
            rows.append({
                "ref": ref, "kind": prefix, "text": text,
                "verdict": (entry or {}).get("verdict"),
                "one_line": (entry or {}).get("one_line"),
                "evidence_ref": (entry or {}).get("evidence_ref"),
                "card_ref": (entry or {}).get("card_ref"),
            })
    return {
        "concerns": rows,
        "surfaced": appeared,
        "unanswered": [row["ref"] for row in rows if row["verdict"] is None],
        "open_broken": open_concerns(manifest),
    }
