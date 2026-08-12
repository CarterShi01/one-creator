"""MCP Resource logic for stable board read addresses."""
from __future__ import annotations

import json
from urllib.parse import unquote

import project_scope as P
import resource_contract as RESOURCE
import team_tools as TEAM
import viewer as VIEWER
import workitem_dispatch as DISPATCH

ResourceNotFound = RESOURCE.ResourceNotFound


def templates():
    return [{
        "uriTemplate": "board://{project}/mine",
        "name": "board-mine",
        "title": "Cards assigned to this hand for a project",
        "mimeType": "application/json",
        "annotations": {"audience": ["assistant"], "priority": 0.8},
    }]


def list_(*, visibility="founder"):
    return {"resources": []}


def read(uri: str, *, visibility="founder"):
    project = _project_from_uri(uri)
    if not project:
        raise ResourceNotFound(uri)
    who = VIEWER.resolve()
    if not who:
        raise ResourceNotFound(uri)
    roles = TEAM.roles_for_hand("claude-code")
    out = {"project": project, "executor": "claude-code",
           **_mine_across_boards(roles, "ready", project)}
    kept, orphan = DISPATCH.resolve(out.get("cards") or [], who)
    out["cards"] = kept
    out["count"] = len(kept)
    if orphan:
        out["unattributed"] = len(orphan)
        out["unattributed_note"] = (
            "%s cards have no resolvable owner, so they do not appear in anyone's list."
            % len(orphan))
    return {"contents": [{
        "uri": uri,
        "mimeType": "application/json",
        "text": json.dumps(out, ensure_ascii=False, indent=2),
        "annotations": {"audience": ["assistant"], "priority": 0.8},
    }]}


def _project_from_uri(uri):
    prefix = "board://"
    if not str(uri or "").startswith(prefix):
        return None
    rest = uri[len(prefix):]
    parts = [unquote(p) for p in rest.split("/") if p]
    if len(parts) != 2 or parts[1] != "mine":
        return None
    return P.normalize(parts[0])


def _project_live_boards(project_board):
    """The boards that *should* be scanned for this project. See
    `recall_api._project_live_boards` for the matching criteria and
    rationale -- the two implementations must stay in lockstep, or the
    same person could see different cards depending on which surface
    they look from.

    Switched from `live_boards` to `pickup_boards`, which incidentally
    fixed a pre-existing scope leak: `live_boards` did not filter by
    project, so it would pull in boards belonging to other projects too.
    """
    boards = [project_board]
    try:
        from workitem_boards import pickup_boards
        scanned, _truncated, _dropped = pickup_boards(project_board)
    except Exception:  # noqa: BLE001
        return boards
    return sorted(set(scanned) | {project_board})


def _mine_across_boards(roles, status, project_board, limit=50):
    cards = []
    scanned = _project_live_boards(project_board)
    truncated = False
    for slug in scanned:
        got = _list_for_roles(roles, status=status, board=slug, limit=limit)
        for card in got.get("cards") or []:
            if len(cards) >= limit:
                truncated = True
                break
            entry = dict(card)
            entry["board"] = slug
            cards.append(entry)
        if truncated:
            break
    return {"board": project_board, "boards_scanned": scanned,
            "roles": sorted(set(roles or [])), "status": status,
            "count": len(cards), "cards": cards, "truncated": truncated}


def _list_for_roles(roles, status="ready", board=None, limit=50):
    import kanban_tools as K
    return K.list_for_roles(roles, status=status, board=board, limit=limit)
