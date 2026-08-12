#!/usr/bin/env python3
"""selftest_pickup_e2e — 取活→干活→收卡 的**整条 usecase 链**(ADR 0110 收尾验收)。

## 为什么要这一个(前面那些不够)

`selftest_kanban_run` / `selftest_work_claim` / `selftest_card_mailbox` 测的都是**原语**。
但 bridge 退役之后,「一张卡怎么从 ready 走到 done」这条路第一次**完全由 usecase 层拼起来**:

    pull_next.run      → awaiting_hand_multi 取候选 → split_and_acquire 领租约
    report_work.signal → 投信号事件 → **手自己收卡**(两段式:verify 再写卡)

原语各自绿 ≠ 拼起来是通的。历史上正是这个接缝出过两次静默失效:
① `awaiting_hand` 照抄 Hermes 的 `status="running"` 判据 → 新面上取活**恒空**;
② `report_work.signal` 收卡前先 `LEASE.release` → 中间一段窗口别的手能把卡领走。
两个都不报错。所以这一条测的是**接缝**,不是原语。

⚠️ 不经 MCP 传输层(本沙箱无 `mcp` 包)。`pull_next.run` 的模块依赖全部可注入,
   这里注入的是**真模块**(只 stub 掉 io/scope/身份三样),所以走的是真代码路径。

Run:  OC_BACKLOG_BIN=<backlog> PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_pickup_e2e.py
"""
import asyncio
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402

import backlog_backend as B  # noqa: E402
import kanban_backlog_facade as F  # noqa: E402
import kanban_backlog_run as R  # noqa: E402
import kanban_tools as K  # noqa: E402
import pull_next  # noqa: E402
import report_work as RW  # noqa: E402
import runner_execution as EXECUTION  # noqa: E402
import run_outbox  # noqa: E402
import work_lease as LEASE  # noqa: E402

results = []
P, U = "e2e", "wi_pickup"
BOARD = "%s/%s" % (P, U)


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌"), name, (" — " + str(detail)) if detail else "")


async def _io(fn, *a, **kw):
    """MCP 侧是 `asyncio.to_thread`;这里直调,语义相同(同步函数)。"""
    return fn(*a, **kw)


def _scope(board):
    async def scope_visible(io, ctx, project, board_arg, name):
        return {"board": board, "via": "test"}, None
    return scope_visible


class _Viewer:
    @staticmethod
    def resolve():
        return _PC.current_or(None)

    @staticmethod
    def is_anonymous():
        return False

    @staticmethod
    def deny(name):
        return {"error": "denied"}


# ★ 身份用**真的** `principal_ctx`,不用替身。
#
# 判据(这一条本身就是被测对象):`pull_next` 的 `PC_mod` 是可注入的,而 `report_work`
# 在模块级 `import principal_ctx` —— **两处必须解析到同一个身份**,否则
# `work_lease.holder_key()` 会算出两个持有者,于是"手自己领的卡自己写不进去"。
# 用替身喂前者、真 contextvar 喂后者,恰好会**掩盖**这个接缝;所以两边都走真的。
import principal_ctx as _PC  # noqa: E402


class _Reach:
    @staticmethod
    def gate(board, ctx):
        return None


class _Boards:
    @staticmethod
    def board_projects(*a, **kw):
        return {BOARD: P}


class _Dispatch:
    @staticmethod
    def resolve(cards, viewer):
        return cards, []

    @staticmethod
    def filter_by_executor(cards, executor):
        return cards, []


async def main():
    if not B.binary():
        print("⏭  SKIP selftest_pickup_e2e — 无 backlog 二进制(设 OC_BACKLOG_BIN 后可跑)")
        return 0
    tmp = tempfile.mkdtemp(prefix="oc-e2e-")
    os.environ["OC_MEMORY_ROOT"] = tmp
    os.environ["OC_LEASE_DB"] = os.path.join(tmp, "oc.db")
    os.environ["OC_HAND_LABEL"] = "cc-a"
    _PC.set_current("u1")          # 真身份进 contextvar —— 两条 usecase 都从这里取

    import memory_space  # noqa: PLC0415
    B.register_memory_space(projects=memory_space.projects, units=memory_space.units,
                            unit_dir=memory_space.unit_dir)
    R.register_run_plane(lease=LEASE, outbox=run_outbox,
                         external_executor=lambda role: "cc" if role == "dev" else None)

    B.init_unit(P, U)
    g = B.create_graph(P, U, [{"title": "父:定契约"}, {"title": "子:按契约实现", "depends_on": [0]}])
    parent, child = g["ids"]
    F.reassign(parent, "dev", board=BOARD)
    F.reassign(child, "dev", board=BOARD)
    check("[准备] 两卡图 + assignee=dev(外部手角色)", g["ok"], g.get("error"))

    class _P:
        @staticmethod
        async def resolve(ctx, project=None, board=None):
            return {"board": BOARD, "via": "test"}

    async def pull(hand_label):
        os.environ["OC_HAND_LABEL"] = hand_label
        # `pickup_boards(board, viewer)` → (boards, truncated, dropped)
        return await pull_next.run(
            _io, lambda *a, **kw: ([BOARD], False, []), project=P, board=BOARD,
            K_mod=K, PC_mod=_PC, P_mod=_P,
            REACH_mod=_Reach, VIEWER_mod=_Viewer, LEASE_mod=LEASE,
            BOARDS_mod=_Boards, DISPATCH_mod=_Dispatch)

    # ── ① 取活:只有 ready 的父卡进队列(子卡依赖未满足)────────────────────
    out_a = await pull("cc-a")
    ids_a = [c["id"] for c in out_a.get("awaiting") or []]
    check("[①] ★ 手 A 取到 ready 的父卡", parent in ids_a, ids_a)
    run_a = next((c.get("run_id") for c in out_a.get("awaiting") or []
                  if c.get("id") == parent), None)
    check("[①] ★ work_next 同次领取就返回可用于 work_signal 的非空整数 run_id",
          isinstance(run_a, int) and run_a > 0, run_a)
    check("[①] ★ 依赖未满足的子卡**不进**队列(DAG 真的在挡)", child not in ids_a, ids_a)

    # ── ② 并发:手 B 同时取,同一张卡不会被派两次 ──────────────────────────
    out_b = await pull("cc-b")
    ids_b = [c["id"] for c in out_b.get("awaiting") or []]
    check("[②] ★ 手 B 拿不到同一张卡(租约排他,不是靠 .locks/)", parent not in ids_b, ids_b)

    # ── ③ 崩溃 → 租约过期 → 手 B 接管 ─────────────────────────────────────
    with LEASE._conn() as conn:                      # 模拟 A 崩了:把租约提前过期
        conn.execute("UPDATE work_lease SET expires_at=0 WHERE board=? AND card_id=?",
                     (BOARD, parent))
    out_b2 = await pull("cc-b")
    check("[③] ★ A 崩溃后租约过期,B 接管得到同一张卡",
          parent in [c["id"] for c in out_b2.get("awaiting") or []])

    held = LEASE.held_by(BOARD, parent)
    check("[③] 租约现在归 B", (held or {}).get("holder") == "u1/cc-b", held)
    check("[③] 接管生成新 run_id(旧 run 立刻失效)",
          str((held or {}).get("run_id")) != str(run_a), held)

    # ── ④ 迟到的 complete:A 带着旧 run 回来收卡 → 必须被拒且不写卡 ────────

    os.environ["OC_HAND_LABEL"] = "cc-a"
    late = await RW.signal(_io, _scope(BOARD), parent, "run-A-old", "done",
                           result="我(A)以为我还在做")
    check("[④] ★★ 迟到的 complete 被拒(ok=False 上浮到手,不是只报'信号已投递')",
          late.get("ok") is False, late.get("reason"))
    check("[④] ★★ 且卡**没有**被写成 done", F.get(parent, board=BOARD)["status"] != "done",
          F.get(parent, board=BOARD)["status"])

    # ── ⑤ B 正常收卡 → DAG 推进,子卡变 ready ─────────────────────────────
    os.environ["OC_HAND_LABEL"] = "cc-b"
    rid = (LEASE.held_by(BOARD, parent) or {}).get("run_id")
    check("[⑤] 当前租约的 run_id 非空", rid is not None, rid)
    EXECUTION.checkpoint(
        execution_id="exec-parent", board=BOARD, card_id=parent, owner="u1",
        runner_id="cc-b", driver="hermes-acp", executor="hermes",
        claim_run_id=rid, state="terminal",
        external_handle={"gateway_run_id": "gw-parent",
                         "terminal_outcome": {"sig": "done", "result": "契约 v1"}})
    ok = await RW.signal(_io, _scope(BOARD), parent, rid, "done",
                         result="契约 v1", summary="给子卡:字段用 snake_case",
                         runner_id="cc-b")
    check("[⑤] B 收卡成功", (ok.get("terminal") or {}).get("ok"), ok.get("terminal"))
    check("[⑤] 卡落 done", F.get(parent, board=BOARD)["status"] == "done")
    check("[⑤] ★ 终态即时释放租约", LEASE.held_by(BOARD, parent) is None)
    evidence = EXECUTION.latest(BOARD, parent, "u1")
    check("[⑤] ★ 收卡后清除待重交终态，但保留Gateway执行证据",
          "terminal_outcome" not in evidence["external_handle"]
          and evidence["external_handle"].get("gateway_run_id") == "gw-parent",
          evidence)
    check("[⑤] ★ DAG 推进:子卡变 ready",
          [c["id"] for c in F.list_ready(board=BOARD)["ready"]] == [child])

    # ── ⑥ 事件流完整(收卡留下 done 事件,游标能推进)──────────────────────
    evs = R.events_since(0, board=BOARD)
    check("[⑥] OUTBOX 里有 signal + done 两类事件",
          {"signal", "done"} <= {e["kind"] for e in evs}, sorted({e["kind"] for e in evs}))

    # ── ⑦ 交接保真:summary 优先进下游 ────────────────────────────────────
    done_ev = [e for e in evs if e["kind"] == "done"][-1]
    check("[⑦] ★ done 事件里带着给下游的 summary(交接不丢)",
          "snake_case" in str((done_ev.get("payload") or {}).get("summary")), done_ev.get("payload"))

    # ── ⑧ 没带交接时:自描述占位符 + 可审计事件 ───────────────────────────
    out_c = await pull("cc-b")
    check("[⑧] 子卡现在可被领取", child in [c["id"] for c in out_c.get("awaiting") or []])
    rid2 = (LEASE.held_by(BOARD, child) or {}).get("run_id")
    await RW.signal(_io, _scope(BOARD), child, rid2, "done")     # 什么都不带
    body = F.get(child, board=BOARD)
    missing = [e for e in R.events_since(0, board=BOARD)
               if (e["payload"] or {}).get("handoff") == "missing"]
    check("[⑧] ★ 报 done 却没带交接 → 留下一条 handoff:missing 告警(不静默)",
          len(missing) == 1, "%d 条" % len(missing))
    check("[⑧] 卡仍然收掉了(不惩罚已干完的活)", body["status"] == "done", body["status"])

    # ── ⑨ root 已被单卡归档/查不到时，WorkItem 级取消仍须幂等收敛 ──────────
    canceled = R.cancel_subgraph("TASK-NOPE", board=BOARD)
    check("[⑨] ★ root 缺席不把 WorkItem 永久锁死；整板无活卡时取消幂等成功",
          canceled.get("ok") is True and not canceled.get("failed"), canceled)

    shutil.rmtree(tmp, ignore_errors=True)
    ok_n, n = sum(results), len(results)
    print("\n== %d/%d checks passed ==" % (ok_n, n))
    if ok_n != n:
        return 1
    print("✅ 取活→并发排他→崩溃接管→迟到被拒→收卡→DAG 推进→交接保真,整条 usecase 链通。")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
