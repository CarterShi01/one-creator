"""Distribution access and receipt invariants."""

from datetime import datetime, timezone
from typing import Protocol


class DistributionActorLike(Protocol):
    actor_ref: str
    may_read: bool
    may_write_receipt: bool

OUTCOMES = frozenset({"prepared", "applied", "verified", "rolled_back", "failed"})
TARGETS = frozenset({"claude-code", "codex", "hermes"})


def require_read(actor: DistributionActorLike) -> None:
    if not actor.may_read:
        raise PermissionError("distribution_read_forbidden")


def require_receipt_write(actor: DistributionActorLike) -> None:
    if not actor.may_write_receipt:
        raise PermissionError("distribution_receipt_forbidden")


def normalize_receipt(command: dict, actor: DistributionActorLike) -> dict:
    require_receipt_write(actor)
    outcome = str(command.get("outcome") or "")
    if outcome not in OUTCOMES:
        raise ValueError("invalid_outcome")
    receipt_id = str(command.get("receipt_id") or "")
    target = str(command.get("target") or "")
    digest = str(command.get("digest") or "")
    if not receipt_id or target not in TARGETS:
        raise ValueError("invalid_receipt")
    stamp = str(command.get("timestamp") or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
    context_refs = command.get("context_refs") or []
    if (not isinstance(context_refs, list) or len(context_refs) > 8
            or any(not isinstance(ref, str)
                   or not (ref.startswith("team://construction/")
                           or ref.startswith("team://draft/"))
                   or len(ref) > 500 for ref in context_refs)):
        raise ValueError("invalid_context_refs")
    return {
        "owner_ref": actor.actor_ref,
        "receipt_id": "distribution:" + receipt_id,
        "type": "distribution", "timestamp": stamp, "actor": actor.actor_ref,
        "target_refs": [f"distribution://target/{target}",
                        f"distribution://artifact/{digest}",
                        *dict.fromkeys(context_refs)],
        "outcome": outcome,
        "evidence_refs": [str(value) for value in command.get("evidence_refs") or [f"artifact://{digest}"]],
    }


__all__ = ["normalize_receipt", "require_read", "require_receipt_write"]
