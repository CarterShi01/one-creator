#!/usr/bin/env python3
"""跨越交集的端到端交接测试 —— 「经 work_signal 完成的卡,给下游留下了什么」。

**三个 case 各自钉死一件事**(与 Hermes 时代逐字相同的三条业务判据):

  A 同时给 result+summary → 下游应读到 **summary**(结构化交接优先于一行结论)
  B 只给 result           → 下游应读到 **result**(实证 `handoff = result` 的回退分支真的存在)
  C 两个都不给            → 下游应读到**自描述占位符**,且留下一条 `handoff:missing` 告警事件
                            (旧行为是静默塞 "done (external hand)",下游会当成上游真实产出)

## 2026-08-11:交接的**载体**换了,三条判据一条没换(ADR 0112)

| | Hermes 时代 | 现在 |
|---|---|---|
| 收卡谁做 | `bridge.tick()` 读到信号后原生 complete | **手自己收**(`usecases/report_work.signal`)|
| 交接落在哪 | 卡的 `result` 列 → 原生 `build_worker_context` 渲染进子卡 brief | `done` 事件的 payload(`oc.db` OUTBOX)|
| 下游怎么读 | `K.get(child)["context"]`(原生渲染)| `INHERITED` 边(`card_mailbox.compile_inherited`)|

**所以断言的落点从"子卡 context 全文"换成"done 事件的 payload"** —— 那是新模型里
交接真正经过的那道门。`build_worker_context` 是 Hermes 原生函数,新执行面上不存在,
继续断言它等于断言一个已经不在的东西。

★ 与 `selftest_pickup_e2e` ⑦⑧ **不重复**:那边只覆盖 A(给了 summary)与 C(都不给),
  **case B 的回退分支只有这里覆盖**。而 B 恰恰是历史上最可疑的一格 —— 早年只有一篇标注
  「非现状权威」的文档声称有回退,源码在 gitignored 的 vendor 里没人复核过。

⚠️ 走**真的** `report_work.signal`,不复刻它的逻辑:占位符常量、收卡顺序、
   「不在信号处 release 租约」那条并发纪律,全都只在生产路径上成立。在测试里抄一份
   等于测一份影子实现。
"""
import asyncio
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # tests/ → brain-mcp 根(import _paths 解析)
import _paths  # noqa: F401,E402

import backlog_backend as B  # noqa: E402
import card_mailbox as MAILBOX  # noqa: E402
import kanban_backlog_facade as F  # noqa: E402
import kanban_backlog_run as R  # noqa: E402
import principal_ctx as PC  # noqa: E402
import report_work as RW  # noqa: E402  —— 占位符常量从生产路径取,不在测试里抄一份
import run_outbox  # noqa: E402
import work_lease as LEASE  # noqa: E402

results = []
_payloads = {}   # case → done 事件 payload,失败时 dump 出来做诊断
P, U = "handoff", "wi_chain"
BOARD = "%s/%s" % (P, U)
HOLDER_HAND = "cc-a"


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


async def _io(fn, *a, **kw):
    """MCP 侧是 `asyncio.to_thread`;这里直调,语义相同(同步函数)。"""
    return fn(*a, **kw)


def _scope(io, ctx, project, board, name):
    async def _resolve():
        return {"board": BOARD, "via": "test"}, None
    return _resolve()


async def _external_card_done(title, *, result=None, summary=None):
    """跑**完整**外部手闭环:建卡 → 领租约 → 手 signal(它自己收卡)。"""
    card = F.create(title, assignee="dev", board=BOARD)["id"]
    rid = "run-%s" % card
    LEASE.acquire(BOARD, card, LEASE.holder_key({"user": "u1", "hand": HOLDER_HAND}), rid)
    out = await RW.signal(_io, _scope, card, rid, "done", result=result, summary=summary)
    return card, rid, out


def _done_payload(card):
    """这张卡的 `done` 事件 payload —— 新模型里交接真正经过的那道门。"""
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
    PC.set_current("u1")          # 真身份进 contextvar —— `report_work._holder` 从这里取

    import memory_space  # noqa: PLC0415
    B.register_memory_space(projects=memory_space.projects, units=memory_space.units,
                            unit_dir=memory_space.unit_dir)
    MAILBOX.register_card_backend(get_card=B.get_card, list_cards=B.list_cards,
                                  run_cli=B._cli, write_lock=B._WRITE_LOCK)
    R.register_run_plane(lease=LEASE, outbox=run_outbox)
    B.init_unit(P, U)

    # ── A. result + summary 都给 → 下游应读到 summary(结构化交接优先于一行结论)────
    pa, _, out_a = await _external_card_done(
        "A 父卡:改了鉴权中间件",
        result="RESULT_A_已合并 PR #123",
        summary="SUMMARY_A_把 session 校验挪到中间件;下游别再在 handler 里重复校验")
    check("A: 手自己收卡完成", (out_a.get("terminal") or {}).get("ok"), str(out_a.get("terminal")))
    pl_a = _payloads["A"] = _done_payload(pa)
    check("★A: 给了 summary → 交接里带着 SUMMARY", "SUMMARY_A_" in str(pl_a.get("summary")),
          str(pl_a)[:120])

    # ── B. 只给 result → 实证「回退分支」到底存不存在 ────────────────────────────
    #     若这一格红 → 说明**没有回退**:每一张只报了 result 的外部卡,
    #     其下游交接一直是空的(主路径级信息丢失,而且是静默的)。
    pb, _, out_b = await _external_card_done(
        "B 父卡:只报了一行结论", result="RESULT_B_已修复超时,改在连接池层重试")
    check("B: 手自己收卡完成", (out_b.get("terminal") or {}).get("ok"), str(out_b.get("terminal")))
    pl_b = _payloads["B"] = _done_payload(pb)
    check("★★B: 只给 result → 交接里仍有 RESULT(证明 summary→result 回退分支存在)",
          "RESULT_B_" in str(pl_b.get("result")),
          "回退不存在!只报 result 的卡,下游交接会是空的" if "RESULT_B_" not in str(pl_b) else "")

    # ── C. 两个都不给 → 自描述占位符 + 可审计告警事件(不再静默)──────────────────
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

    # ── 回归护栏:旧占位符不该再出现在任何地方 ───────────────────────────────────
    check("回归:'done (external hand)' 已从交接链彻底消失",
          not any("done (external hand)" in str(p) for p in _payloads.values()))

    ok, n = sum(results), len(results)
    if ok != n:   # 失败时把 payload 原文 dump 出来 —— 直接看出交接到底带了什么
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
