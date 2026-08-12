#!/usr/bin/env python3
"""notify_awaiting -- zero-token push notification for "a card is waiting on you" (the modern home
for functionality that used to live behind a bridge-era spawn hook).

## What this replaces

In the bridge era, this notification fired at the moment of spawn: the dispatcher assigned a card to
an external hand, which started `bridge.py` to hold the run, and that in turn fired off a Lark message
("a card is waiting, go handle it via CC @role"). One card, one process -- dedup came for free.

Once bridge was removed and external hands switched from being pushed work to pulling it (leasing via
`/work`), there is no longer a "spawn" moment for this notification to hang off of. The underlying need
didn't go away: the founder can't watch the cockpit continuously, and "something is waiting on you"
still needs an out-of-band channel.

## What shape it takes in the new architecture

Copying the old trigger point isn't possible -- that moment no longer exists. Instead this is rebuilt
in the shape of its peers in the current architecture:

  - Periodic scan, fire only past a threshold -- same pattern as `learning-heartbeat.sh` (three age
    checks, only pushes once a card is stale enough)
  - Zero LLM, zero token -- runs as a native cron job with `--no_agent`, same as `housekeeping_tick`;
    `capability-map.md` lists Lark notifications as a "free channel" and this keeps that promise
  - Exception-first -- if nothing is waiting on you, it sends nothing at all (not a "still fine" ping
    on every tick)
  - Pull-model semantics -- the push only says "there's new work"; the human still has to run `/work`
    to pull it. It never assigns work, edits a card, or touches a lease -- it does not break the
    single-writer rule.

## The three tests for "counts as waiting on you"

1. Candidates come from `awaiting_hand_multi` -- the exact same function `/work`'s pickup surface
   uses. Sharing the source is what guarantees "notified as waiting" and "shows up when you go pull"
   never disagree.
2. Already-leased cards don't count -- an active lease on a card means a hand is already on it;
   pinging again would just be noise. The check is `work_lease.held_map`, the same source the
   cockpit's lease column reads.
3. Each card fires at most once -- dedup rides on the OUTBOX's idempotency key (`<card>:notify`); no
   new state table. On a repeat scan of the same card, `emit_event` returns `dedup=True` and it's
   skipped.
   > Deliberately does not re-notify after a card gets unblocked: the push is a signal that new work
   > exists, not a nag to finish it. Nagging belongs to `/next`, which already sequences attention
   > exception-first.

Usage (Hermes no-agent cron, e.g. every 10 minutes):
    */10 * * * *  OC_HERMES_SRC=/opt/hermes /opt/hermes/.venv/bin/python \\
                  /one-creator/brain-mcp/offline/housekeeping/notify_awaiting.py [board]
"""
import os
import sys

# Walk up to find the brain-mcp root and import _paths (same as housekeeping_tick).
_R = os.path.dirname(os.path.abspath(__file__))
while _R != os.path.dirname(_R) and not os.path.isfile(os.path.join(_R, "_paths.py")):
    _R = os.path.dirname(_R)
sys.path.insert(0, _R)
import _paths  # noqa: F401,E402
import kanban_tools as K  # noqa: E402
import work_lease as LEASE  # noqa: E402


def _live_boards():
    """The boards worth scanning are simply the boards that exist (`known_boards()`).

    The `live_boards()` compensation layer that used to sit here has been removed. It existed only
    because Hermes had no primitive for deleting a board, so `known_boards()` grew monotonically and
    never shrank back down. Under the current design, closing a unit means archiving its entire unit
    directory (`memory_space.archive_unit`, which prefixes it with an underscore so `units()`
    naturally stops listing it) -- boards now genuinely disappear. With nothing left to compensate
    for, the compensation layer should go too.
    """
    return K.known_boards() or []


def collect(boards=None, emit=None, held_map=None):
    """Scans for cards that nobody is working on and that haven't been notified yet. Returns
    `[{board, id, title, assignee}]`.

    `emit` / `held_map` are injectable so offline selftests never touch the real OUTBOX or lease
    store.
    """
    emit = emit or K.emit_event
    held_of = held_map or LEASE.held_map
    targets = list(dict.fromkeys(boards or _live_boards() or []))
    if not targets:
        return []

    try:
        raw = K.awaiting_hand_multi(targets)
    except Exception as error:  # noqa: BLE001 -- if the scan fails, send nothing; don't take the cron down
        print("notify_awaiting: awaiting_hand_multi 失败:%s" % error, file=sys.stderr)
        return []

    held_cache = {}
    fresh = []
    for card in (raw.get("awaiting") or []):
        board, cid = card.get("board"), card.get("id")
        if not board or not cid:
            continue
        if board not in held_cache:
            try:
                held_cache[board] = held_of(board) or {}
            except Exception:  # noqa: BLE001 -- lease lookup failed: skip conservatively (better to miss a notification than send a wrong one)
                held_cache[board] = None
        held = held_cache[board]
        if held is None or cid in held:
            continue                      # already leased (or undecidable) -> don't notify
        # Idempotency-key dedup: emit returns dedup=True on a repeat scan of the same card.
        res = emit(cid, "status", payload={"notified": "awaiting-hand"},
                   idempotency_key="%s:notify" % cid, board=board) or {}
        if res.get("error") or res.get("dedup"):
            continue
        fresh.append({"board": board, "id": cid,
                      "title": card.get("title"), "assignee": card.get("assignee")})
    return fresh


def render(cards):
    """Renders a single Lark message. Only ever called when there are cards -- there is no "nothing today" message."""
    lines = ["🔔 有 %d 张卡在等你(去 CC 里 `/work` 领)" % len(cards)]
    for c in cards[:10]:
        lines.append("  · [%s] %s — %s" % (c.get("assignee") or "-",
                                           c.get("title") or c["id"], c["board"]))
    if len(cards) > 10:
        lines.append("  …… 另有 %d 张" % (len(cards) - 10))
    return "\n".join(lines)


def main(argv):
    board = argv[0] if argv else None
    cards = collect([board] if board else None)
    if not cards:
        print("notify_awaiting: 没有在等的卡,不发(exception-first)")
        return 0
    text = render(cards)
    try:
        import lark_notify                                # noqa: PLC0415
        ok, detail = lark_notify.send_text(text)
        print("notify_awaiting: %d 张 → 飞书 %s(%s)"
              % (len(cards), "已发" if ok else "失败", detail))
    except Exception as error:  # noqa: BLE001 -- a failed notification shouldn't turn the cron run red
        print("notify_awaiting: 飞书发送异常(仅本地日志):%s" % error, file=sys.stderr)
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
