"""Automated Runner claim policy.

The server is the authority for whether a WorkItem may be consumed without a
person pressing ``next``.  A client supplied ``automated=true`` is therefore a
request for the stricter lane, never an assertion of permission.

Fail-closed rules:

* the board must resolve to an active WorkItem;
* ``autonomy`` must be exactly ``mode-a``;
* when ``execution_policy.allowed_hand_refs`` is non-empty, the Runner must
  present one of those hand refs.

Human ``work_next`` calls do not pass through this filter, preserving the
interactive workflow for mode-b and legacy WorkItems.
"""

from oc_app.domains.workitem.models.tool_policy import compile_policy, valid_policy
from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository


def _open_store():
    return ObjectDbWorkItemRepository()


def _board_slug(manifest):
    runtime = manifest.get("runtime") if isinstance(manifest, dict) else None
    ref = str((runtime or {}).get("board_ref") or "")
    return ref.removeprefix("kanban://") or None


def _manifests(source, limit):
    """Adapt legacy injected fixtures and the native typed repository."""
    if hasattr(source, "list"):
        return list((source.list().get("items") or [])[:max(1, int(limit))])
    return [item.model_dump(mode="json") for item in source.items()[:max(1, int(limit))]]


def policy_by_board(store=None, limit=2000):
    """Return active WorkItem policy indexed by canonical board slug.

    ``None`` means the authority could not be read.  That is deliberately
    distinct from an empty mapping so callers can disclose the failure.
    """
    try:
        source = store or _open_store()
        listing = _manifests(source, limit)
    except Exception:  # noqa: BLE001 -- an unavailable policy store must deny automation
        return None

    out = {}
    for manifest in listing:
        if manifest.get("status") != "active":
            continue
        board = _board_slug(manifest)
        if not board:
            continue
        policy = manifest.get("execution_policy")
        policy = policy if isinstance(policy, dict) else {}
        tool_policy = policy.get("tool_policy")
        if not valid_policy(tool_policy):
            # Rolling compatibility for durable pre-F5 manifests.  The exact
            # same compiler is used by new WorkItem writes; this is not a
            # second policy source.
            tool_policy = compile_policy(manifest.get("labels"), manifest.get("autonomy"))
        out[board] = {
            "workitem_id": manifest.get("id"),
            "autonomy": manifest.get("autonomy"),
            "preferred_hand_refs": tuple(
                str(ref) for ref in (policy.get("preferred_hand_refs") or []) if ref),
            "allowed_hand_refs": tuple(str(ref) for ref in (policy.get("allowed_hand_refs") or [])
                                       if ref),
            "tool_policy": tool_policy,
        }
    return out


def filter_automated(cards, *, hand_ref=None, store=None):
    """Return ``(eligible, stats)`` for an unattended Runner claim.

    The reason counters are intentionally aggregate: they make the skip
    observable without leaking other WorkItems' policy details into a response.
    """
    index = policy_by_board(store=store)
    stats = {
        "mode_b_or_unset": 0,
        "inactive_or_unknown": 0,
        "hand_not_allowed": 0,
        "policy_unavailable": index is None,
    }
    if index is None:
        return [], stats

    eligible = []
    presented = str(hand_ref or "").strip()
    for card in cards or []:
        policy = index.get(str((card or {}).get("board") or ""))
        if policy is None:
            stats["inactive_or_unknown"] += 1
            continue
        if policy.get("autonomy") != "mode-a":
            stats["mode_b_or_unset"] += 1
            continue
        allowed = policy.get("allowed_hand_refs") or ()
        if allowed and presented not in allowed:
            stats["hand_not_allowed"] += 1
            continue
        decorated = dict(card)
        decorated["tool_policy"] = dict(policy["tool_policy"])
        eligible.append(decorated)
    return eligible, stats


__all__ = ["filter_automated", "policy_by_board"]
