#!/usr/bin/env python3
"""selftest_notify_awaiting -- the three correctness criteria for the "cards
are waiting on you" push notification, reconstructed for the pull model.

Getting any of these three wrong **never raises an error** -- it just shows
up as "notifications are too noisy" or "notifications never arrive":

  1. A card that's already been picked up **doesn't page** (an active lease
     means a hand is already on it; paging again would just be noise).
  2. The same card **pages at most once** (enforced via the OUTBOX
     idempotency key, no separate state table needed).
  3. When nothing is waiting, **nothing is sent at all** (exception-first --
     there's no such thing as a "nothing to report today" message).

All dependencies are injected; this never touches a real OUTBOX, a real
lease, or real Feishu/Lark.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402

import importlib.util as _ilu  # noqa: E402

_spec = _ilu.spec_from_file_location(
    "notify_awaiting",
    os.path.join(os.path.dirname(HERE), "offline", "housekeeping", "notify_awaiting.py"))
NA = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(NA)

results = []
BOARD = "p/wi_x"


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌"), name, (" — " + str(detail)) if detail else "")


class _Emit:
    """Fake OUTBOX: replicates `emit_event`'s idempotency semantics (a second call with the same card+key is deduplicated)."""

    def __init__(self):
        self.seen = set()
        self.calls = 0

    def __call__(self, card, kind, payload=None, idempotency_key=None, board=None, **kw):
        self.calls += 1
        key = (card, idempotency_key)
        if key in self.seen:
            return {"ok": True, "dedup": True}
        self.seen.add(key)
        return {"ok": True, "event_id": len(self.seen)}


def main():
    cards = [{"board": BOARD, "id": "T-1", "title": "写契约", "assignee": "dev"},
             {"board": BOARD, "id": "T-2", "title": "已被领走的", "assignee": "dev"}]
    NA.K.awaiting_hand_multi = lambda boards, **kw: {"awaiting": cards}

    # -- 1. already-claimed cards don't page --
    emit = _Emit()
    out = NA.collect([BOARD], emit=emit, held_map=lambda b: {"T-2": {"holder": "u1/cc-a"}})
    ids = [c["id"] for c in out]
    check("[①] ★ 未被领走的卡进推送", ids == ["T-1"], ids)
    check("[①] ★ 已被领走的卡**不喊**(有手在做,再喊是骚扰)", "T-2" not in ids)

    # -- 2. the same card pages at most once (deduped via idempotency key) --
    again = NA.collect([BOARD], emit=emit, held_map=lambda b: {"T-2": {"holder": "u1/cc-a"}})
    check("[②] ★ 第二次扫到同一张卡 → 不重复喊", again == [], again)

    # -- 3. nothing waiting -> nothing sent --
    NA.K.awaiting_hand_multi = lambda boards, **kw: {"awaiting": []}
    check("[③] ★ 没有在等的卡 → 空(exception-first,不发'今日无事')",
          NA.collect([BOARD], emit=_Emit(), held_map=lambda b: {}) == [])

    # -- 4. lease unreadable -> skip conservatively (better silent than wrong) --
    NA.K.awaiting_hand_multi = lambda boards, **kw: {"awaiting": cards}

    def _boom(board):
        raise RuntimeError("lease down")

    check("[④] ★ 租约层不可用 → 一张都不喊(fail-closed,不是全喊)",
          NA.collect([BOARD], emit=_Emit(), held_map=_boom) == [])

    # -- 5. fetching the live surface blows up -> send nothing, and don't take cron down with it --
    def _boom2(boards, **kw):
        raise RuntimeError("board gone")

    NA.K.awaiting_hand_multi = _boom2
    check("[⑤] 取活面异常 → 返回空而不是抛(cron 不该因此变红)",
          NA.collect([BOARD], emit=_Emit(), held_map=lambda b: {}) == [])

    # -- 6. rendering: list only what's waiting, with board name --
    text = NA.render([{"board": BOARD, "id": "T-1", "title": "写契约", "assignee": "dev"}])
    check("[⑥] 消息里有卡数、标题、板名", "1 张卡" in text and "写契约" in text and BOARD in text, text)

    ok, n = sum(results), len(results)
    print("\n== %d/%d checks passed ==" % (ok, n))
    if ok != n:
        return 1
    print("✅ 有卡才响 · 已领走不喊 · 只喊一次 · 租约不可用时 fail-closed。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
