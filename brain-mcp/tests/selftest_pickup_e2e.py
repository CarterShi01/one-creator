#!/usr/bin/env python3
"""selftest_pickup_e2e: the **entire usecase chain** of picking up work,
working it, and collecting it (final acceptance for the bridge
retirement).

## Why this file exists (the earlier ones aren't enough)

`selftest_kanban_run` / `selftest_work_claim` / `selftest_card_mailbox`
each test **primitives**. But after the bridge was retired, "how a card
travels from ready to done" is, for the first time, **entirely
assembled by the usecase layer**:

    pull_next.run      -> awaiting_hand_multi pulls candidates -> split_and_acquire takes the lease
    report_work.signal -> emits a signal event -> **the hand collects
                           its own card** (two-phase: verify, then write
                           the card)

Each primitive being green does not mean the assembly works. Historically
this exact seam has failed silently twice:
1. `awaiting_hand` copied Hermes's `status="running"` criterion
   verbatim -> pickup on the new surface returned **always empty**;
2. `report_work.signal` called `LEASE.release` before collecting the
   card -> during the resulting window, another hand could grab the
   card.
Neither failure raised an error. So this file tests the **seam**, not
the primitives.

Warning: this doesn't go through the MCP transport layer (this sandbox
has no `mcp` package). All of `pull_next.run`'s module dependencies are
injectable, and what's injected here is the **real modules** (only
io / scope / identity are stubbed), so this exercises the real code
path.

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
    """On the MCP side this runs via `asyncio.to_thread`; here it's called directly, with identical semantics (a synchronous function)."""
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


# * Identity uses the **real** `principal_ctx`, not a stand-in.
#
# The reasoning (this is itself part of what's under test):
# `pull_next`'s `PC_mod` is injectable, while `report_work` does a
# module-level `import principal_ctx` -- **both must resolve to the
# same identity**, or `work_lease.holder_key()` would compute two
# different holders, meaning a hand couldn't write into the very card
# it just picked up. Feeding a stand-in to the first and the real
# contextvar to the second would happen to **mask** exactly this seam;
# so both sides use the real thing.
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
    _PC.set_current("u1")          # a real identity goes into the contextvar -- both usecases read it from here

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

    # -- 1. pickup: only ready parent cards enter the queue (child cards have unmet dependencies) --------------------------
    out_a = await pull("cc-a")
    ids_a = [c["id"] for c in out_a.get("awaiting") or []]
    check("[①] ★ 手 A 取到 ready 的父卡", parent in ids_a, ids_a)
    run_a = next((c.get("run_id") for c in out_a.get("awaiting") or []
                  if c.get("id") == parent), None)
    check("[①] ★ work_next 同次领取就返回可无损回传的字符串 run_id",
          isinstance(run_a, str) and run_a.startswith("run_") and len(run_a) == 36,
          run_a)
    check("[①] ★ 依赖未满足的子卡**不进**队列(DAG 真的在挡)", child not in ids_a, ids_a)

    # -- 2. concurrency: hand B picks up at the same time, the same card is never dispatched twice --------------------------
    out_b = await pull("cc-b")
    ids_b = [c["id"] for c in out_b.get("awaiting") or []]
    check("[②] ★ 手 B 拿不到同一张卡(租约排他,不是靠 .locks/)", parent not in ids_b, ids_b)

    # -- 3. crash -> lease expires -> hand B takes over --------------------------
    with LEASE._conn() as conn:                      # simulate A crashing: force the lease to expire early
        conn.execute("UPDATE work_lease SET expires_at=0 WHERE board=? AND card_id=?",
                     (BOARD, parent))
    out_b2 = await pull("cc-b")
    check("[③] ★ A 崩溃后租约过期,B 接管得到同一张卡",
          parent in [c["id"] for c in out_b2.get("awaiting") or []])

    held = LEASE.held_by(BOARD, parent)
    check("[③] 租约现在归 B", (held or {}).get("holder") == "u1/cc-b", held)
    check("[③] 接管生成新 run_id(旧 run 立刻失效)",
          str((held or {}).get("run_id")) != str(run_a), held)

    # -- 4. a late complete: A comes back with a stale run to collect the card -> must be rejected and must not write the card --------------------------

    os.environ["OC_HAND_LABEL"] = "cc-a"
    late = await RW.signal(_io, _scope(BOARD), parent, "run-A-old", "done",
                           result="我(A)以为我还在做")
    check("[④] ★★ 迟到的 complete 被拒(ok=False 上浮到手,不是只报'信号已投递')",
          late.get("ok") is False, late.get("reason"))
    check("[④] ★★ 且卡**没有**被写成 done", F.get(parent, board=BOARD)["status"] != "done",
          F.get(parent, board=BOARD)["status"])

    # -- 5. B collects the card normally -> the DAG advances, the child card becomes ready --------------------------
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

    # -- 6. the event stream is complete (collecting the card leaves a done event, the cursor can advance) --------------------------
    evs = R.events_since(0, board=BOARD)
    check("[⑥] OUTBOX 里有 signal + done 两类事件",
          {"signal", "done"} <= {e["kind"] for e in evs}, sorted({e["kind"] for e in evs}))

    # -- 7. handoff fidelity: summary flows downstream first --------------------------
    done_ev = [e for e in evs if e["kind"] == "done"][-1]
    check("[⑦] ★ done 事件里带着给下游的 summary(交接不丢)",
          "snake_case" in str((done_ev.get("payload") or {}).get("summary")), done_ev.get("payload"))

    # -- 8. when no handoff is provided: a self-describing placeholder + an auditable event --------------------------
    out_c = await pull("cc-b")
    check("[⑧] 子卡现在可被领取", child in [c["id"] for c in out_c.get("awaiting") or []])
    rid2 = (LEASE.held_by(BOARD, child) or {}).get("run_id")
    await RW.signal(_io, _scope(BOARD), child, rid2, "done")     # carries nothing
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
