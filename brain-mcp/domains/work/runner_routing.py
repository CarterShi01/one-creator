"""Server-side Runner execution placement.

This is a claim pre-filter, not a scheduler and not a second queue.  It combines
the declared Role placement order with the presence projection owned by the
Activity domain.  ``work_lease`` remains the authority and resolves races.

**Usability is not decided here.**  Whether a seat is fresh enough, healthy and
has room is presence's own rule, and this module asks for the seats that already
passed it.  A local copy of that rule was the previous shape; two copies of one
predicate drift, and the drift is invisible until a Runner is either starved or
handed a card it cannot run.  What stays here is genuinely work's: role tiers,
board policy, and whether the calling Runner is the one that should take a card.
"""
from __future__ import annotations

from ports import PortSet

import runner_policy


_PORTS = PortSet(role_placements=lambda _role: [], presence=None)


def register_role_placements(fn):
    _PORTS.configure(role_placements=fn)


def register_presence(fn):
    """Bind the presence source: ``() -> [schedulable node projection]``.

    Unbound means presence is unavailable, and unavailable means no card is
    dispatched.  That is deliberate: the alternative — assuming every seat is
    usable — dispatches unattended work to nodes nobody can confirm exist.
    """
    _PORTS.configure(presence=fn)


def _placements(role):
    try:
        return list((_PORTS.get("role_placements") or (lambda _role: []))(role) or [])
    except Exception:  # noqa: BLE001 -- unknown Team declaration must deny, never guess
        return []


def _project_allowed(node, project):
    wanted = str(project or "").strip()
    projects = {str(value or "").strip() for value in (node.get("projects") or [])}
    return bool(wanted and wanted in projects)


def _eligible(node, *, project, allowed_hands):
    """Work's own half of the filter, over seats presence already vouched for.

    The ``kind`` check is redundant with presence, which never reports a
    non-Runner as schedulable, and it stays anyway: dispatching unattended work
    into a session a person is sitting in is the one failure here that cannot be
    undone by retrying, so it is refused in both places.
    """
    if str(node.get("kind") or "runner") != "runner":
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
        source = _PORTS.get("presence")
        if source is None:
            stats["presence_unavailable"] = True
            return [], stats
        try:
            nodes = source(owner)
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
                      if _eligible(node, project=project, allowed_hands=allowed)]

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
            str(node.get("node_id") or node.get("runner_id") or "") == stable_runner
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


__all__ = ["filter_by_placement", "register_presence", "register_role_placements"]
