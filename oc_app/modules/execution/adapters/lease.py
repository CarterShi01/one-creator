"""Execution lease projection; Prefect remains external run authority."""
from __future__ import annotations

import secrets

from . import prefect_execution as PX
from . import plan_gateway as KB


def holder_key(holder):
    if isinstance(holder, dict):
        return "%s/%s" % (holder.get("user") or "anonymous", holder.get("hand") or "unknown")
    return str(holder or "anonymous/unknown")


def _card(board, card_id):
    project, unit = str(board).split("/", 1)
    return KB.get_card(project, unit, card_id)


def held_by(board, card_id):
    card = _card(board, card_id)
    run_id = (card or {}).get("run_id")
    if not run_id:
        return None
    try:
        state = PX.flow_state(run_id) if PX.is_prefect_run(run_id) else "INTERACTIVE"
    except Exception:
        return None
    if state in {"COMPLETED", "FAILED", "CANCELLED", "CRASHED"}:
        return None
    return {"holder": (card or {}).get("runner_holder") or "prefect",
            "run_id": run_id, "expires_in_s": None, "state": state}


def held_map(board):
    project, unit = str(board).split("/", 1)
    out = {}
    for card in KB.list_cards(project, unit):
        held = held_by(board, card["id"])
        if held:
            out[card["id"]] = held
    return out


def acquire(board, card_id, holder, run_id=None):
    current = held_by(board, card_id)
    owner = holder_key(holder)
    if current and current.get("holder") != owner:
        return {"ok": False, "reason": "already-held", "lease": current}
    token = str(run_id or ("interactive-" + secrets.token_hex(12)))
    KB.annotate(str(card_id), board=board, run_id=token, runner_holder=owner)
    return {"ok": True, "run_id": token, "holder": owner, "lease": held_by(board, card_id)}


def verify(board, card_id, holder, run_id):
    if PX.is_prefect_run(run_id):
        return PX.verify(run_id, board, card_id)
    current = held_by(board, card_id)
    ok = bool(current and str(current.get("run_id")) == str(run_id)
              and str(current.get("holder")) == holder_key(holder))
    return {"ok": ok, "reason": "ok" if ok else "run-or-holder-superseded"}


def renew(board, card_id, holder, run_id):
    return verify(board, card_id, holder, run_id)


def release(board, task_id):
    KB.annotate(str(task_id), board=board, run_id="", runner_holder="")
    return {"ok": True}


def split_and_acquire(board, cards, holder=None):
    fresh, leased = [], []
    for card in cards:
        result = acquire(board, card["id"], holder, card.get("run_id"))
        (fresh if result.get("ok") else leased).append(
            {**card, **({"run_id": result.get("run_id")} if result.get("ok") else {})})
    return fresh, leased


def split_and_acquire_multi(cards, holder=None, default_board=None):
    fresh, leased = [], []
    for card in cards:
        a, b = split_and_acquire(card.get("board") or default_board, [card], holder)
        fresh += a; leased += b
    return fresh, leased


def prioritize_owned_multi(cards, holder=None, default_board=None):
    owner = holder_key(holder)
    return sorted(cards, key=lambda card: 0 if ((held_by(card.get("board") or default_board,
                  card["id"]) or {}).get("holder") == owner) else 1)


def owned_keys_multi(cards, holder=None, default_board=None):
    owner = holder_key(holder)
    return {(card.get("board") or default_board, card["id"]) for card in cards
            if ((held_by(card.get("board") or default_board, card["id"]) or {}).get("holder") == owner)}
