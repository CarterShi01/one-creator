"""Read-only WorkItem manifests with Backlog graph/runtime aggregates."""

import re

import _repo


_STATUS_ALIAS = {
    "ready": "ready", "todo": "ready", "scheduled": "ready", "triage": "ready",
    "running": "running",
    "blocked": "blocked", "review": "blocked",
    "done": "done",
    "archived": "archived",
}
_ROLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")


def _open_store():
    _repo.ensure_brain_mcp()
    from workitem_object_store import WorkItemObjectStore
    return WorkItemObjectStore()


def _graph_reader():
    _repo.ensure_brain_mcp()
    import kanban_tools
    return kanban_tools.subgraph


def _role_ref(value):
    text = str(value or "").strip()
    if text.startswith("agent://"):
        text = text[len("agent://"):]
    return "agent://" + text if _ROLE.fullmatch(text) else None


def _root_parts(manifest):
    runtime = manifest.get("runtime") or {}
    board_ref = str(runtime.get("board_ref") or "")
    root_ref = str(runtime.get("root_card_ref") or "")
    if not board_ref.startswith("kanban://") or not root_ref.startswith(board_ref + "/"):
        return None, None
    return board_ref[len("kanban://"):], root_ref[len(board_ref) + 1:]


def _empty_summary():
    return {"total": None, "done": None, "running": None, "blocked": None,
            "ready": None, "complete": False}


def _aggregate(manifest, graph=None, graph_unavailable=False):
    business_status = manifest.get("status")
    runtime = manifest.get("runtime") or {}
    binding_state = runtime.get("binding_state")
    exceptions = []

    if binding_state == "failed":
        exceptions.append({"kind": "binding-failed", "count": 1,
                           "summary": "Root Card binding failed"})
    if graph_unavailable:
        exceptions.append({"kind": "graph-unavailable", "count": 1,
                           "summary": "Backlog execution graph is unavailable"})

    if graph is None:
        summary = _empty_summary()
        current_role_refs = None
        current_hand_refs = None
        truncated = False
        unknown_count = 0
    else:
        cards = list(graph.get("cards") or [])
        statuses = [_STATUS_ALIAS.get(str(card.get("status") or "").lower(), "unknown")
                    for card in cards]
        summary = {
            "total": len(cards),
            "done": statuses.count("done"),
            "running": statuses.count("running"),
            "blocked": statuses.count("blocked"),
            "ready": statuses.count("ready"),
            "complete": not bool(graph.get("truncated")),
        }
        truncated = bool(graph.get("truncated"))
        unknown_count = statuses.count("unknown")
        active = [(card, status) for card, status in zip(cards, statuses)
                  if status in ("running", "blocked")]
        if not active:
            active = [(card, status) for card, status in zip(cards, statuses)
                      if status == "ready"]
        current_role_refs = sorted({ref for ref in
                                    (_role_ref(card.get("assignee")) for card, _status in active)
                                    if ref})
        hand_observable = all("hand_ref" in card for card, _status in active) if active else True
        current_hand_refs = (sorted({str(card.get("hand_ref")) for card, _status in active
                                     if str(card.get("hand_ref") or "").startswith("hand://")})
                             if hand_observable else None)
        if summary["blocked"]:
            exceptions.append({"kind": "blocked-cards", "count": summary["blocked"],
                               "summary": "%d Cards are blocked" % summary["blocked"]})
        if truncated:
            exceptions.append({"kind": "graph-truncated", "count": 1,
                               "summary": "Execution counts are truncated"})
        if unknown_count:
            exceptions.append({"kind": "unknown-card-status", "count": unknown_count,
                               "summary": "%d Cards have an unknown status" % unknown_count})

    if business_status == "accepted":
        execution_state = "completed"
    elif business_status == "canceled":
        execution_state = "canceled"
    elif binding_state == "pending":
        execution_state = "pending"
    elif binding_state == "failed":
        execution_state = "blocked"
    elif graph is None or truncated or unknown_count:
        execution_state = "unknown"
    elif summary["blocked"]:
        execution_state = "blocked"
    elif summary["running"]:
        execution_state = "running"
    elif summary["ready"]:
        execution_state = "ready"
    elif summary["total"] and summary["done"] == summary["total"]:
        execution_state = "awaiting-acceptance"
    else:
        execution_state = "unknown"

    return {
        "state": execution_state,
        "summary": summary,
        "current_role_refs": current_role_refs,
        "current_hand_refs": current_hand_refs,
        "exceptions": exceptions,
    }


def read(limit=500, store=None, graph_reader=None):
    """List WorkItems once, deriving Card counts without creating a second runtime."""
    maximum = max(1, min(int(limit), 1000))
    source = store or _open_store()
    listing = source.list()
    manifests = list(listing.get("items") or [])[:maximum]
    reader = graph_reader
    output = []
    for manifest in manifests:
        graph = None
        graph_unavailable = False
        board, root_id = _root_parts(manifest)
        if root_id:
            try:
                if reader is None:
                    reader = _graph_reader()
                graph = reader(root_id, board=board, limit=5000)
                if not isinstance(graph, dict) or graph.get("error"):
                    graph = None
                    graph_unavailable = True
            except Exception:  # The manifest remains useful when execution storage is unavailable.
                graph = None
                graph_unavailable = True
        item = dict(manifest)
        item["_execution"] = _aggregate(
            manifest, graph=graph, graph_unavailable=graph_unavailable)
        output.append(item)
    return output


__all__ = ["read"]
