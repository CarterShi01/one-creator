#!/usr/bin/env python3
"""notify_awaiting — the zero-token push for "a card is waiting on you" (the landing spot, under the current architecture, of an older notification feature).

## What it replaces

In the bridge era, this notification was tied to the moment of spawn: the dispatcher
assigned a card to an external hand, which started `bridge.py` to hold the run, which in
turn fired off a Feishu message ("a card is waiting, go handle it @role"). One card, one
process — deduplication was automatic.

After bridge was removed and external hands switched from push to pull (claiming a lease
via `/work`), there is no "spawn" moment anymore, so that push notification lost its
trigger point. The feature itself isn't obsolete: the founder can't watch the cockpit at
all times, and "something is waiting for you" still needs an out-of-band channel.

## What shape it should take under the current architecture

Copying the old trigger point verbatim is impossible — that moment no longer exists.
Rebuild it in the shape of comparable pieces already in the current architecture:

  · **Periodic scan, fire only past a threshold** — same pattern as `learning-heartbeat.sh`
    (three age checks, push only once a limit is exceeded).
  · **Zero LLM, zero token** — a native cron job run with `--no_agent`, same pattern as
    `housekeeping_tick`; `capability-map.md` lists Feishu notifications as a "free
    channel", and this stays within that discipline.
  · **Exception-first** — if no card is waiting on you, it sends nothing at all (rather
    than reporting "all clear" on every tick).
  · **Pull-model semantics** — the push only says "there's new work"; the human still has
    to `/work` to pull it themselves. It never assigns work, edits a card, or touches a
    lease — the single-writer rule stays intact.

## Three criteria (what counts as "waiting on you")

1. **Candidates come from `awaiting_hand_multi`** — the same function that backs the
   `/work` pull surface. Using the same source guarantees you'll never get a notification
   that says "there's something" only to find nothing when you go look.
2. **A card already claimed doesn't count** — an active work lease on a card means a hand
   is already on it; pinging again would just be noise. The check is
   `work_lease.held_map`, the same source the cockpit's lease column reads from.
3. **Each card is only announced once** — deduplicated via the OUTBOX's idempotency key
   (`<card>:notify`), with no new state table. On the second scan of the same card,
   `emit_event` returns `dedup=True` and the card is skipped.
   > Deliberately NOT implemented: re-announcing after a card is unblocked. The push is a
   > signal that "there's new work," not a nag. Nagging is `/next`'s job — it already
   > prioritizes attention exception-first.

Usage (Hermes no-agent cron, e.g. every 10 minutes):
    */10 * * * *  OC_HERMES_SRC=/opt/hermes /opt/hermes/.venv/bin/python \\
                  /one-creator/brain-mcp/offline/housekeeping/notify_awaiting.py [board]

"""
import os
import sys

# restructure: walk up to find the brain-mcp root, then import _paths (same as housekeeping_tick)
_R = os.path.dirname(os.path.abspath(__file__))
while _R != os.path.dirname(_R) and not os.path.isfile(os.path.join(_R, "_paths.py")):
    _R = os.path.dirname(_R)
sys.path.insert(0, _R)
import _paths  # noqa: F401,E402
import kanban_tools as K  # noqa: E402
import work_lease as LEASE  # noqa: E402


def _live_boards():
    """The boards to scan are the boards that currently exist (`known_boards()`).

    The `live_boards()` compensation layer that used to sit here has been removed. Its
    entire reason for existing was that Hermes has no primitive for deleting a board, so
    `known_boards()` only ever grew and never shrank. Under the current design, closing a
    unit means archiving its whole directory (`memory_space.archive_unit`, which prefixes
    it with an underscore so `units()` naturally stops listing it) — so a board can
    genuinely disappear now. The thing the compensation was working around no longer
    exists, so the compensation was retired too.

"""
    return K.known_boards() or []


def collect(boards=None, emit=None, held_map=None):
    """Scan for cards that nobody is working on and that haven't been announced yet.
    Returns `[{board, id, title, assignee}]`.

    `emit` / `held_map` are injectable so offline selftest doesn't touch the real
    OUTBOX or leases.

"""
    emit = emit or K.emit_event
    held_of = held_map or LEASE.held_map
    targets = list(dict.fromkeys(boards or _live_boards() or []))
    if not targets:
        return []

    try:
        raw = K.awaiting_hand_multi(targets)
    except Exception as error:  # noqa: BLE001 — if the scan fails, send nothing rather than crash the cron job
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
            except Exception:  # noqa: BLE001 — if the lease can't be read, skip conservatively (better to miss an announcement than to announce wrongly)
                held_cache[board] = None
        held = held_cache[board]
        if held is None or cid in held:
            continue                      # already claimed (or undecidable) -- don't announce
        # deduped via idempotency key: emit returns dedup=True the second time this card is scanned
        res = emit(cid, "status", payload={"notified": "awaiting-hand"},
                   idempotency_key="%s:notify" % cid, board=board) or {}
        if res.get("error") or res.get("dedup"):
            continue
        fresh.append({"board": board, "id": cid,
                      "title": card.get("title"), "assignee": card.get("assignee")})
    return fresh


def render(cards):
    """Send one Feishu message. Only called when there are cards to report -- there's no "nothing today" message."""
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
    except Exception as error:  # noqa: BLE001 — a notification failure shouldn't turn the cron job red
        print("notify_awaiting: 飞书发送异常(仅本地日志):%s" % error, file=sys.stderr)
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
