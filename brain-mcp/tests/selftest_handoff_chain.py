#!/usr/bin/env python3
"""End-to-end handoff test spanning the intersection point -- "what does a card completed via
work_signal leave behind for downstream?"

Three cases, each pinning down one business rule (identical, word for word, to the rules from the
Hermes era):

  A. Both result and summary given -> downstream should read summary (structured handoff outranks a
     one-line result)
  B. Only result given -> downstream should read result (proves the `handoff = result` fallback branch
     genuinely exists)
  C. Neither given -> downstream should read a self-describing placeholder, plus a `handoff:missing`
     warning event gets recorded (the old behavior silently inserted "done (external hand)," which
     downstream would mistake for real upstream output)

## The handoff's carrier changed; none of the three rules did

| | Hermes era | Now |
|---|---|---|
| Who receives the card | `bridge.tick()` reads the signal and completes it natively | The hand receives it itself (`usecases/report_work.signal`) |
| Where the handoff lands | The card's `result` column -> rendered by native `build_worker_context` into the child card's brief | The `done` event's payload (`oc.db` OUTBOX) |
| How downstream reads it | `K.get(child)["context"]` (native rendering) | The `INHERITED` edge (`card_mailbox.compile_inherited`) |

So the assertion target moved from "the child card's full context" to "the done event's payload" --
that's the gate the handoff actually passes through in the new model. `build_worker_context` is a
native Hermes function that doesn't exist on the current execution surface; continuing to assert
against it would mean asserting against something that's already gone.

This does not overlap with `selftest_pickup_e2e`'s cases 7-8: those only cover A (summary given) and
C (neither given), so case B's fallback branch is covered nowhere else. B happens to be historically
the most suspect of the three cases -- in the early days, the only claim that a fallback existed at
all came from a single document explicitly marked as non-authoritative for current state, backed by
source code sitting in a gitignored vendor directory that nobody had reviewed.

This deliberately drives the real `report_work.signal` rather than reimplementing its logic:
placeholder constants, card-collection ordering, and the "don't release the lease at signal time"
concurrency rule all only hold on the production path. Copying them into the test would just mean
testing a shadow implementation.
"""
import asyncio
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # tests/ -> brain-mcp root (so import _paths resolves)
import _paths  # noqa: F401,E402

import backlog_backend as B  # noqa: E402
import card_mailbox as MAILBOX  # noqa: E402
import kanban_backlog_facade as F  # noqa: E402
import kanban_backlog_run as R  # noqa: E402
import principal_ctx as PC  # noqa: E402
import report_work as RW  # noqa: E402  -- placeholder constants come from the production path, never copied into the test
import run_outbox  # noqa: E402
import work_lease as LEASE  # noqa: E402

results = []
_payloads = {}   # case -> done event payload, dumped out for diagnosis on failure
P, U = "handoff", "wi_chain"
BOARD = "%s/%s" % (P, U)
HOLDER_HAND = "cc-a"


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


async def _io(fn, *a, **kw):
    """The MCP side wraps this in `asyncio.to_thread`; here it's called directly, with identical semantics (it's a sync function)."""
    return fn(*a, **kw)


def _scope(io, ctx, project, board, name):
    async def _resolve():
        return {"board": BOARD, "via": "test"}, None
    return _resolve()


async def _external_card_done(title, *, result=None, summary=None):
    """Runs the full external-hand loop: create the card, lease it, then the hand signals (it receives its own card)."""
    card = F.create(title, assignee="dev", board=BOARD)["id"]
    rid = "run-%s" % card
    LEASE.acquire(BOARD, card, LEASE.holder_key({"user": "u1", "hand": HOLDER_HAND}), rid)
    out = await RW.signal(_io, _scope, card, rid, "done", result=result, summary=summary)
    return card, rid, out


def _done_payload(card):
    """This card's `done` event payload -- the gate the handoff actually passes through in the new model."""
    evs = [e for e in R.events_since(0, board=BOARD, limit=1000)
           if e["card"] == card and e["kind"] == "done"]
    return (evs[-1].get("payload") or {}) if evs else {}


async def main():
    if not B.binary():
        print("⏭  SKIP selftest_handoff_chain — 无 backlog 二进制(设 OC_BACKLOG_BIN 后可跑)")
        return 0
    d = tempfile.mkdtemp(prefix="oc-handoff-")
    os.environ["OC_MEMORY_ROOT"] = d
    os.environ["OC_LEASE_DB"] = os.path.join(d, "oc.db")
    os.environ["OC_HAND_LABEL"] = HOLDER_HAND
    PC.set_current("u1")          # a real identity goes into the contextvar -- `report_work._holder` reads it from here

    import memory_space  # noqa: PLC0415
    B.register_memory_space(projects=memory_space.projects, units=memory_space.units,
                            unit_dir=memory_space.unit_dir)
    MAILBOX.register_card_backend(get_card=B.get_card, list_cards=B.list_cards,
                                  run_cli=B._cli, write_lock=B._WRITE_LOCK)
    R.register_run_plane(lease=LEASE, outbox=run_outbox)
    B.init_unit(P, U)

    # -- A. Both result and summary given -> downstream should read summary (structured handoff
    #    outranks a one-line result) --------------------------------------------
    pa, _, out_a = await _external_card_done(
        "A 父卡:改了鉴权中间件",
        result="RESULT_A_已合并 PR #123",
        summary="SUMMARY_A_把 session 校验挪到中间件;下游别再在 handler 里重复校验")
    check("A: 手自己收卡完成", (out_a.get("terminal") or {}).get("ok"), str(out_a.get("terminal")))
    pl_a = _payloads["A"] = _done_payload(pa)
    check("★A: 给了 summary → 交接里带着 SUMMARY", "SUMMARY_A_" in str(pl_a.get("summary")),
          str(pl_a)[:120])

    # -- B. Only result given -> proves whether the fallback branch actually exists ------------
    #     If this case goes red, it means there is no fallback: every external card that only
    #     reported a result has been leaving its downstream handoff empty this whole time -- a
    #     silent, main-path-level information loss.
    pb, _, out_b = await _external_card_done(
        "B 父卡:只报了一行结论", result="RESULT_B_已修复超时,改在连接池层重试")
    check("B: 手自己收卡完成", (out_b.get("terminal") or {}).get("ok"), str(out_b.get("terminal")))
    pl_b = _payloads["B"] = _done_payload(pb)
    check("★★B: 只给 result → 交接里仍有 RESULT(证明 summary→result 回退分支存在)",
          "RESULT_B_" in str(pl_b.get("result")),
          "回退不存在!只报 result 的卡,下游交接会是空的" if "RESULT_B_" not in str(pl_b) else "")

    # -- C. Neither given -> self-describing placeholder plus an auditable warning event (no
    #    longer silent) ----------------------------------------------------------
    pc, _, out_c = await _external_card_done("C 父卡:手报 done 但什么都没写")
    check("C: 仍完成了卡(不惩罚已干完的活)",
          (out_c.get("terminal") or {}).get("ok"), str(out_c.get("terminal")))
    pl_c = _payloads["C"] = _done_payload(pc)
    check("C: 交接是自描述占位符,不是旧的 'done (external hand)'",
          "未回传交接" in str(pl_c.get("result"))
          and "done (external hand)" not in str(pl_c), str(pl_c)[:120])
    check("★C: 下游读到的是『此处没有交接』的明确声明(而非误导性的假产出)",
          "不要据此推断" in str(pl_c.get("result")))
    missing = [e for e in R.events_since(0, board=BOARD, limit=1000)
               if e["card"] == pc and (e["payload"] or {}).get("handoff") == "missing"]
    check("★C: 留下一条 handoff:missing 告警事件(降级可审计,不静默)",
          len(missing) == 1, f"{len(missing)} 条")

    # -- Regression guard: the old placeholder text should never appear anywhere again --------
    check("回归:'done (external hand)' 已从交接链彻底消失",
          not any("done (external hand)" in str(p) for p in _payloads.values()))

    ok, n = sum(results), len(results)
    if ok != n:   # dump the raw payloads on failure -- makes it immediately visible what the handoff actually carried
        print("\n---- 诊断:done 事件 payload 原文 ----")
        for case, payload in _payloads.items():
            print(f"\n===== case {case} =====\n{payload}")

    shutil.rmtree(d, ignore_errors=True)
    print(f"\n== {ok}/{n} checks passed ==")
    print("✅ 外部手 → 下游 的交接链全程可用(summary 优先 · result 回退 · 缺失不静默)"
          if ok == n else "❌ 交接链有洞 —— 看上面 ★ 行与 payload dump")
    return 0 if ok == n else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
