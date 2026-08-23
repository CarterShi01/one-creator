"""WorkExecution-owned placement policy for automated Card claims.

This is deliberately server-side business policy, not a Runner capability.
It combines Team's declared role tiers with Activity's already-schedulable
presence projection, then leaves race resolution to the lease authority.
"""
from __future__ import annotations


def _project_allowed(node: dict, project: str) -> bool:
    wanted = str(project or "").strip()
    projects = {str(value or "").strip() for value in (node.get("projects") or [])}
    return bool(wanted and wanted in projects)


def _eligible(node: dict, *, project: str, allowed_hands: set[str]) -> bool:
    return (
        str(node.get("kind") or "runner") == "runner"
        and _project_allowed(node, project)
        and (not allowed_hands or str(node.get("hand_ref") or "") in allowed_hands)
    )


def filter_by_placement(cards: list[dict], *, runner_id: str, executor: str,
                        hand_ref: str, project: str, placements_for_role,
                        owned_keys: set[tuple[str, str]] | None = None,
                        nodes: list[dict] | None = None,
                        policies: dict[str, dict] | None = None) -> tuple[list[dict], dict]:
    """Keep Cards this exact live Runner may attempt at the selected Role tier.

    ``nodes`` must already be Activity-schedulable.  Missing presence is a
    denial rather than a best-effort dispatch: unattended execution must not
    be sent to an unverified seat.
    """
    stats = {"owned_recovery": 0, "unknown_role": 0, "no_schedulable_node": 0,
             "runner_not_schedulable": 0, "higher_tier_selected": 0,
             "presence_unavailable": False}
    stable_runner, requested_executor, requested_hand = (str(value or "").strip()
                                                           for value in (runner_id, executor, hand_ref))
    if not (stable_runner and requested_executor and requested_hand) or nodes is None:
        stats["presence_unavailable"] = True
        return [], stats
    policies = policies or {}
    owned = set(owned_keys or ())
    kept: list[dict] = []
    for card in cards or []:
        key = (str(card.get("board") or ""), str(card.get("id") or ""))
        if key in owned:
            stats["owned_recovery"] += 1
            kept.append(card)
            continue
        placements = list(placements_for_role(str(card.get("assignee") or "").strip()) or [])
        if not placements:
            stats["unknown_role"] += 1
            continue
        policy = policies.get(str(card.get("board") or "")) or {}
        allowed = {str(value) for value in (policy.get("allowed_hand_refs") or ()) if value}
        candidates = [node for node in nodes if _eligible(node, project=project, allowed_hands=allowed)]
        preferred = {str(value) for value in (policy.get("preferred_hand_refs") or ()) if value}
        if preferred:
            preferred_nodes = [node for node in candidates if node.get("hand_ref") in preferred]
            if preferred_nodes:
                candidates = preferred_nodes
        selected: list[dict] = []
        priority: int | None = None
        for placement in sorted(placements, key=lambda value: int(value.get("priority") or 0)):
            at_tier = [node for node in candidates
                       if str(node.get("executor") or "") == str(placement.get("hand") or "")]
            if at_tier:
                selected, priority = at_tier, int(placement.get("priority") or 0)
                break
        if not selected:
            stats["no_schedulable_node"] += 1
            continue
        mine = any(str(node.get("node_id") or node.get("runner_id") or "") == stable_runner
                  and str(node.get("executor") or "") == requested_executor
                  and str(node.get("hand_ref") or "") == requested_hand for node in selected)
        if not mine:
            stats["runner_not_schedulable"] += 1
            if priority == 0:
                stats["higher_tier_selected"] += 1
            continue
        kept.append(card)
    return kept, stats


__all__ = ["filter_by_placement"]
