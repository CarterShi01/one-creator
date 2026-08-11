#!/usr/bin/env python3
"""跨越交集的端到端交接测试 —— 「经 work_signal 完成的卡,其子卡究竟读到什么」。

**为什么要单独一个文件(此前这个交集无人覆盖):**
  · `selftest_worker_context.py` 测了交接**内容**,但直调 `K.complete(result=, summary=)` 播种,
    **绕过** work_signal→bridge 整条外部手路径;而且断言写成
    `"PARENT_SUMMARY" in ctx **or** "PARENT_RESULT" in ctx` —— 用 `or` 就分辨不出实际落的是哪个字段。
  · (原 `selftest_bridge.py` 走 bridge、只断言 `active_runs` 投影,从不断言子卡 context;
    bridge 已随 ADR 0110/0111 删除,那个文件也一并删了。)
  → 两者的交集(外部手完成 → 下游子卡的 parent-handoff)是盲区。OC 的叶子角色几乎全是
    `hand: claude-code`(见 docs/design/execution-model.md:51),这个盲区盖住的正是**主路径**。

**三个 case 各自钉死一件事:**
  A 同时给 result+summary → 子卡应读到 **summary**(结构化交接优先)
  B 只给 result           → 子卡应读到 **result**(实证 `handoff_summary = summary if summary
                            is not None else result` 的**回退分支真的存在**)
  C 两个都不给            → 子卡应读到**自描述占位符**,且留下一条 `handoff:missing` 告警事件
                            (旧行为是静默塞 "done (external hand)",下游会当成上游真实产出)

⚠️ **需要 vendor**(`build_worker_context` 是原生 hermes_cli 的函数,不能 mock —— 本测试的全部
价值就在于验证**原生**渲染的实际行为)。裸机/无 vendor 的 CI 跑不到它,run-selftests.sh 的 full 模式
按 `selftest_*.py` glob 自动收录。

Run:  OC_HERMES_SRC=$(pwd)/vendor/hermes-agent PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_handoff_chain.py
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # tests/ → brain-mcp 根(import _paths 解析)
os.environ["OC_CARD_BACKEND"] = "hermes"  # noqa: E402 — ★ 本文件测的是 **Hermes 后端本身**
# (夹具是 `db_path=` / `kb.*`),所以显式钉后端,不跟随全局默认。ADR 0110 把默认翻成 backlog
# 之后这条是它继续有效的原因 —— Hermes 仍是回滚路径,它的闸不该随默认漂而失效。
# ⚠️ 必须在 `import kanban_tools` **之前**:那个开关在 import 期求值(模块末尾的条件 import *)。
import _paths  # noqa: F401,E402
os.environ.setdefault("OC_HERMES_SRC", os.path.join(HERE, "..", "..", "vendor", "hermes-agent"))
import kanban_tools as K  # noqa: E402
import report_work as RW  # noqa: E402  —— 占位符常量从生产路径取,不在测试里抄一份
from hermes_cli import kanban_db as kb  # noqa: E402

results = []
_contexts = {}   # case → 子卡 context 全文,失败时 dump 出来做诊断


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def _external_card_done(db, title, *, result=None, summary=None):
    """跑**完整**外部手闭环:建卡 → claim 拿 run_id → 手 signal → **手自己收卡**。

    ★ 2026-08-11:收卡那一步以前是 `bridge.tick()` 做的(bridge 读到信号后原生 complete)。
    bridge 已随 ADR 0110/0111 删除,收卡搬进了 `usecases/report_work.signal` ——
    本函数照它的顺序与判据复刻(**占位符常量直接从 `report_work` 取**,不在这里抄第二份)。

    ⚠️ 为什么不直接 await 那个真函数:它按 `board` 走,而本测试用 `db_path` 做**临时库隔离**
    (Hermes 路径的既有写法)。硬套会让写落到默认板而不是临时库,测了个寂寞。
    """
    with K._open(None, db) as conn:
        cid = kb.create_task(conn, title=title, assignee="dev", skills=[K.BRIDGE_SKILL])
    rid = K.claim(cid, db_path=db)["run_id"]
    K.signal(cid, rid, "done", result=result, summary=summary, db_path=db)

    handoff = result
    if not str(result or "").strip() and not str(summary or "").strip():
        handoff = RW.MISSING_HANDOFF          # 自描述占位符,别让下游误读
        K.emit_event(cid, "status",
                     payload={"handoff": "missing",
                              "note": "手报 done 未带 result/summary,下游 parent-handoff 已降级为占位符"},
                     run_id=rid, db_path=db)
    done = K.complete(cid, handoff or summary, summary=summary,
                      expected_run_id=rid, db_path=db)
    return cid, rid, ("completed" if (done or {}).get("ok") else "superseded")


def _child_context(db, parent, title):
    """在 parent 下挂一张子卡,返回它的原生 worker context(= 下游 worker 真正读到的东西)。"""
    with K._open(None, db) as conn:
        child = kb.create_task(conn, title=title, assignee="dev", parents=[parent])
    return child, (K.get(child, db_path=db) or {}).get("context") or ""


def _card_result(db, cid):
    with K._open(None, db) as conn:
        t = kb.get_task(conn, cid)
    return getattr(t, "result", None) if t else None


def main():
    d = tempfile.mkdtemp()
    db = os.path.join(d, "kanban.db")
    kb.connect(kb.Path(db)).close()

    # ── A. result + summary 都给 → 子卡应读到 summary(结构化交接优先于一行结论)──────────
    pa, _, act_a = _external_card_done(
        db, "A 父卡:改了鉴权中间件",
        result="RESULT_A_已合并 PR #123",
        summary="SUMMARY_A_把 session 校验挪到中间件;下游别再在 handler 里重复校验")
    check("A: 手自己收卡完成", act_a == "completed" and _card_result(db, pa), str(act_a))
    ca, ctx_a = _child_context(db, pa, "A 子卡:按上游改造 handler")
    _contexts["A"] = ctx_a
    check("A: 子卡 context 非空", len(ctx_a) > 50, f"{len(ctx_a)}B")
    check("★A: 给了 summary → 子卡读到的是 SUMMARY(不是 result)",
          "SUMMARY_A_" in ctx_a,
          "summary 未进 parent-handoff:原生可能只读 task.result" if "SUMMARY_A_" not in ctx_a else "")

    # ── B. 只给 result → 实证「回退分支」到底存不存在 ────────────────────────────────────
    #     这是本测试最重要的一格:此前只有文档(hermes-orchestration-mechanics.md:67,标注
    #     「非现状权威」)声称有 `else result` 回退,源码在 gitignored 的 vendor 里没人复核过。
    #     若这一格红 → 说明**没有回退**,而 bridge 在本次改动前从不写 summary,
    #     即:每一张外部执行的卡,其下游子卡的 parent-handoff 一直是空的(主路径级信息丢失)。
    pb, _, act_b = _external_card_done(
        db, "B 父卡:只报了一行结论", result="RESULT_B_已修复超时,改在连接池层重试")
    check("B: 手自己收卡完成", act_b == "completed", str(act_b))
    cb, ctx_b = _child_context(db, pb, "B 子卡:接着做")
    _contexts["B"] = ctx_b
    check("★★B: 只给 result → 子卡仍读到 RESULT(证明 summary→result 回退分支存在)",
          "RESULT_B_" in ctx_b,
          "回退不存在!外部卡的下游交接会是空的 —— 见本文件 case B 注释" if "RESULT_B_" not in ctx_b else "")

    # ── C. 两个都不给 → 自描述占位符 + 可审计告警事件(不再静默)────────────────────────
    pc, rc, act_c = _external_card_done(db, "C 父卡:手报 done 但什么都没写")
    check("C: 仍完成了卡(不惩罚已干完的活)", act_c == "completed", str(act_c))
    res_c = _card_result(db, pc) or ""
    check("C: 卡的 result 是自描述占位符,不是旧的 'done (external hand)'",
          "未回传交接" in res_c and "done (external hand)" not in res_c, res_c[:60])
    cc, ctx_c = _child_context(db, pc, "C 子卡:下游倒霉蛋")
    _contexts["C"] = ctx_c
    check("★C: 子卡读到的是『此处没有交接』的明确声明(而非误导性的假产出)",
          "未回传交接" in ctx_c or "不要据此推断" in ctx_c)
    evs = [e for e in K.events_since(0, db_path=db, limit=1000)
           if e["card"] == pc and (e["payload"] or {}).get("handoff") == "missing"]
    check("★C: 留下一条 handoff:missing 告警事件(降级可审计,不静默)",
          len(evs) == 1, f"{len(evs)} 条")

    # ── 回归护栏:旧占位符不该再出现在任何地方 ───────────────────────────────────────────
    check("回归:'done (external hand)' 已从交接链彻底消失",
          not any("done (external hand)" in c for c in _contexts.values()))

    ok, n = sum(results), len(results)
    if ok != n:   # 失败时把子卡 context 原文 dump 出来 —— 直接看出原生到底渲染了什么
        print("\n---- 诊断:子卡 context 原文 ----")
        for case, ctx in _contexts.items():
            print(f"\n===== case {case} =====\n{ctx[:1500]}")

    shutil.rmtree(d, ignore_errors=True)
    print(f"\n== {ok}/{n} checks passed ==")
    print("✅ 外部手 → 子卡 的交接链全程可用(summary 优先 · result 回退 · 缺失不静默)"
          if ok == n else "❌ 交接链有洞 —— 看上面 ★ 行与 context dump")
    sys.exit(0 if ok == n else 1)


if __name__ == "__main__":
    main()
