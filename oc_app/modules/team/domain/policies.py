"""Pure Team DraftDecision policies."""

import re

_DRAFT_NAME = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
DRAFT_SCOPES = frozenset({"role", "resource"})
DRAFT_DECISIONS = {"approve": "approved", "dismiss": "dismissed", "revise": "revision_requested"}


def project_slug(value: object) -> str:
    slug = str(value or "").strip().removeprefix("project://")
    if not slug or "/" in slug or ".." in slug:
        raise ValueError("invalid project slug")
    return slug


def validate_draft(*, name: str, target_scope: str, body: str) -> None:
    if not _DRAFT_NAME.fullmatch(str(name or "")):
        raise ValueError("invalid draft name")
    if target_scope not in DRAFT_SCOPES:
        raise ValueError("target_scope must be role or resource")
    if not str(body or "").strip():
        raise ValueError("draft body required")


def decide_draft(row: dict, *, decision: str, decided_by: str,
                 at: str, note: str | None = None) -> dict:
    if decision not in DRAFT_DECISIONS:
        raise ValueError("invalid decision")
    if row.get("status") != "pending":
        raise ValueError("not_pending")
    status = DRAFT_DECISIONS[decision]
    result = None
    if decision == "approve":
        target = "profiles" if row["target_scope"] == "role" else "skills"
        result = {"applies_to": f"oc_app/capabilities/team/{target}/",
                  "next_step": f"Write the approved {row['target_scope']} as a Contexture declaration under {target}/ and open a pull request."}
    updated = dict(row)
    updated.update({"status": status, "decision": {"by": decided_by, "at": at,
                    "note": note, "status": status, "result": result}})
    return updated


__all__ = ["DRAFT_DECISIONS", "DRAFT_SCOPES", "decide_draft",
           "project_slug", "validate_draft"]
