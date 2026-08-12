"""Server-side Runner execution placement.

This is a claim pre-filter, not a scheduler and not a second queue.  It combines
the declared Role placement order with the principal-scoped Runner Node
presence projection.  ``work_lease`` remains the authority and resolves races.
"""
from __future__ import annotations

from ports import PortSet

import runner_node
import runner_policy


_PORTS = PortSet(role_placements=lambda _role: [])


def register_role_placements(fn):
    _PORTS.configure(role_placements=fn)


def _placements(role):
    try:
        return list((_PORTS.get("role_placements") or (lambda _role: []))(role) or [])
    except Exception:  # noqa: BLE001 -- unknown Team declaration must deny, never guess
        return []


def _project_allowed(node, project):
    wanted = str(project or "").strip()
    projects = {str(value or "").strip() for value in (node.get("projects") or [])}
    return bool(wanted and wanted in projects)


def _schedulable(node, *, project, allowed_hands):
    if not node.get("online") or node.get("health") != "ok":
        return False
    try:
        if int(node.get("capacity") or 0) <= int(node.get("active") or 0):
            return False
    except (TypeError, ValueError):
        return False
    if not _project_allowed(node, project):
        return False
    if allowed_hands and str(node.get("hand_ref") or "") not in allowed_hands:
        return False
    return True


def filter_by_placement(cards, *, owner, runner_id, executor, hand_ref, project,
                        owned_keys=None, nodes=None, policies=None):
    """Return cards this Runner may race for at the currently selected tier.

    ``owned_keys`` contains fresh leases already held by this exact Runner.
    Those cards keep their placement so a primary Node coming back online does
    not steal an in-flight fallback run.  The caller still applies WorkItem
    mode/allow-list policy before this function.
    """
    stats = {
        "owned_recovery": 0,
        "unknown_role": 0,
        "no_schedulable_node": 0,
        "runner_not_schedulable": 0,
        "higher_tier_selected": 0,
        "presence_unavailable": False,
    }
    stable_runner = str(runner_id or "").strip()
    requested_executor = str(executor or "").strip()
    requested_hand = str(hand_ref or "").strip()
    if not (owner and stable_runner and requested_executor and requested_hand):
        stats["presence_unavailable"] = True
        return [], stats

    if nodes is None:
        try:
            nodes = runner_node.list_nodes(owner)
        except Exception:  # noqa: BLE001 -- presence is required for unattended placement
            stats["presence_unavailable"] = True
            return [], stats
    if policies is None:
        policies = runner_policy.policy_by_board()
    if policies is None:
        stats["presence_unavailable"] = True
        return [], stats

    owned = set(owned_keys or ())
    kept = []
    for card in cards or []:
        key = (str((card or {}).get("board") or ""), str((card or {}).get("id") or ""))
        if key in owned:
            stats["owned_recovery"] += 1
            kept.append(card)
            continue

        placements = _placements(str((card or {}).get("assignee") or "").strip())
        if not placements:
            stats["unknown_role"] += 1
            continue
        policy = policies.get(str((card or {}).get("board") or "")) or {}
        allowed = {str(value) for value in (policy.get("allowed_hand_refs") or ()) if value}
        candidates = [node for node in nodes
                      if _schedulable(node, project=project, allowed_hands=allowed)]

        preferred = {str(value) for value in (policy.get("preferred_hand_refs") or ()) if value}
        preferred_nodes = [node for node in candidates if node.get("hand_ref") in preferred]
        if preferred_nodes:
            candidates = preferred_nodes

        selected = []
        selected_priority = None
        for placement in sorted(placements, key=lambda item: int(item.get("priority") or 0)):
            hand = str(placement.get("hand") or "")
            at_tier = [node for node in candidates if str(node.get("executor") or "") == hand]
            if at_tier:
                selected, selected_priority = at_tier, int(placement.get("priority") or 0)
                break
        if not selected:
            stats["no_schedulable_node"] += 1
            continue

        mine = any(
            str(node.get("runner_id") or "") == stable_runner
            and str(node.get("executor") or "") == requested_executor
            and str(node.get("hand_ref") or "") == requested_hand
            for node in selected)
        if not mine:
            stats["runner_not_schedulable"] += 1
            if selected_priority == 0:
                stats["higher_tier_selected"] += 1
            continue
        kept.append(card)
    return kept, stats


__all__ = ["filter_by_placement", "register_role_placements"]
