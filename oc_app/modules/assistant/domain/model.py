"""Pure identity, target and Provider wire-shape rules for the assistant."""

from __future__ import annotations

from dataclasses import dataclass
import re

from oc_app.kernel.permissions import require_permission


_TARGET = re.compile(
    r"^(?:project|goal|area|task|memory|notebook|infra|team)://"
    r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,191}$"
)


class AssistantStateConflict(RuntimeError):
    """The requested interaction no longer matches the active run state."""

    code = "assistant-conflict"


class AssistantCapabilityMissing(RuntimeError):
    """The configured Resident cannot honor the complete Cockpit contract."""

    code = "assistant-capability-missing"


@dataclass(frozen=True, slots=True)
class AssistantActor:
    ref: str
    founder: bool
    permissions: frozenset[str] = frozenset()


def require_assistant(actor: AssistantActor) -> str:
    require_permission(actor.permissions, "assistant.use")
    return actor.ref


def authorize_target(value: object) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    if not _TARGET.fullmatch(text):
        raise ValueError("action_target_ref has an invalid shape")
    return text


def require_owned_run(value: object, actor: AssistantActor) -> None:
    row = value if isinstance(value, dict) else {}
    metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
    if metadata.get("schema") != "oc.resident-assistant-entry/1":
        raise PermissionError("run is not an OC Cockpit assistant run")
    if metadata.get("owner_ref") != actor.ref:
        raise PermissionError("run belongs to another principal")


def shape_run(value: object) -> dict:
    row = value if isinstance(value, dict) else {}
    controls = row.get("active_controls")
    return {
        "run_id": str(row.get("run_id") or "")[:128] or None,
        "session_id": str(row.get("session_id") or "")[:128] or None,
        "status": str(row.get("status") or "unknown")[:64],
        "last_event_id": str(row.get("last_event_id") or "")[:128] or None,
        "terminal_state": str(row.get("terminal_state") or "")[:64] or None,
        "active_controls": [str(item)[:64] for item in controls[:16]]
        if isinstance(controls, list) else [],
        "pending_approval_id": str(row.get("pending_approval_id") or "")[:128] or None,
        "pending_clarification_id": str(
            row.get("pending_clarification_id") or row.get("pending_clarify_id") or ""
        )[:128] or None,
    }


def require_pending_interaction(value: object, field: str, interaction_id: str) -> None:
    row = value if isinstance(value, dict) else {}
    expected = str(row.get(field) or "")
    if not expected or expected != interaction_id:
        raise AssistantStateConflict(f"{field} does not match the active run interaction")


def require_resident_capabilities(value: object) -> dict:
    row = value if isinstance(value, dict) else {}
    features = row.get("features")
    feature_map = features if isinstance(features, dict) else row
    required = (
        "run_submission",
        "run_events_sse",
        "run_stop",
        "run_approval_response",
        "run_clarification_response",
        "run_messages",
        "session_resources",
    )
    missing = [name for name in required if feature_map.get(name) is not True]
    modes = feature_map.get("run_message_modes")
    if not isinstance(modes, list) or not {"steer", "queue"}.issubset(modes):
        missing.append("run_message_modes[steer,queue]")
    if missing:
        raise AssistantCapabilityMissing(
            "Resident Hermes is missing required capabilities: " + ", ".join(missing)
        )
    return row


__all__ = [
    "AssistantActor", "AssistantCapabilityMissing", "AssistantStateConflict",
    "authorize_target", "require_assistant", "require_owned_run",
    "require_pending_interaction", "require_resident_capabilities", "shape_run",
]
