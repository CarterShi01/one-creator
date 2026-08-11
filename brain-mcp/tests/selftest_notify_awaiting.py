#!/usr/bin/env python3
"""selftest_notify_awaiting — 「有卡等你」推送的三条判据(ADR 0018 在拉模型下的重建)。

这三条错了都**不会报错**,只会表现成"通知很吵"或"通知不来":

  ① 已被领走的卡**不喊**(有活租约 = 已经有手在做,再喊就是骚扰)
  ② 同一张卡**只喊一次**(靠 OUTBOX 幂等键,不新建状态表)
  ③ 没有在等的卡就**一个字都不发**(exception-first,没有"今日无事"这种消息)

全部注入依赖,不碰真 OUTBOX / 真租约 / 真飞书。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ["OC_CARD_BACKEND"] = "backlog"   # 与其它新面选测一致,显式钉后端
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
    """假 OUTBOX:复刻 `emit_event` 的幂等语义(同 card+key 第二次 → dedup)。"""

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

    # ── ① 已被领走的不喊 ──────────────────────────────────────────────────
    emit = _Emit()
    out = NA.collect([BOARD], emit=emit, held_map=lambda b: {"T-2": {"holder": "u1/cc-a"}})
    ids = [c["id"] for c in out]
    check("[①] ★ 未被领走的卡进推送", ids == ["T-1"], ids)
    check("[①] ★ 已被领走的卡**不喊**(有手在做,再喊是骚扰)", "T-2" not in ids)

    # ── ② 同一张卡只喊一次(幂等键去重)────────────────────────────────────
    again = NA.collect([BOARD], emit=emit, held_map=lambda b: {"T-2": {"holder": "u1/cc-a"}})
    check("[②] ★ 第二次扫到同一张卡 → 不重复喊", again == [], again)

    # ── ③ 没有在等的卡 → 不发 ─────────────────────────────────────────────
    NA.K.awaiting_hand_multi = lambda boards, **kw: {"awaiting": []}
    check("[③] ★ 没有在等的卡 → 空(exception-first,不发'今日无事')",
          NA.collect([BOARD], emit=_Emit(), held_map=lambda b: {}) == [])

    # ── ④ 租约读不到 → 保守跳过(宁可不喊,不错喊)────────────────────────
    NA.K.awaiting_hand_multi = lambda boards, **kw: {"awaiting": cards}

    def _boom(board):
        raise RuntimeError("lease down")

    check("[④] ★ 租约层不可用 → 一张都不喊(fail-closed,不是全喊)",
          NA.collect([BOARD], emit=_Emit(), held_map=_boom) == [])

    # ── ⑤ 取活面炸了 → 不发,也不把 cron 弄崩 ─────────────────────────────
    def _boom2(boards, **kw):
        raise RuntimeError("board gone")

    NA.K.awaiting_hand_multi = _boom2
    check("[⑤] 取活面异常 → 返回空而不是抛(cron 不该因此变红)",
          NA.collect([BOARD], emit=_Emit(), held_map=lambda b: {}) == [])

    # ── ⑥ 渲染:只列在等的,带板名 ────────────────────────────────────────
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
