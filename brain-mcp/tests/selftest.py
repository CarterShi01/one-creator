#!/usr/bin/env python3
"""Pass/fail cases for brain-mcp's **basic card loop** -- runs against an
isolated temporary space and never touches a real board.

Exercises the path CC walks every day: `list_ready -> get -> claim ->
record progress -> close the card`, plus the block path.

## Fixtures migrated from Hermes to the new execution surface

The **business semantics under test haven't changed**; only the fixtures
and where three actions land have:

| Before (Hermes) | Now (new execution surface) | Why |
|---|---|---|
| `kb.create_task` + `db_path=` | `B.init_unit` + `B.create_graph` | the card's source of truth moved to Backlog markdown |
| `K.claim` (ready->running) | `LEASE.acquire` (take a lease) | "in flight" is now a **lease** concern; the card's own status doesn't change; `claim` has been removed |
| `K.comment` | `card_mailbox.write_notes` | comments were replaced by four typed edges: progress -> NOTES, finding -> FINDING |
| `K.complete(...)` | `K.complete(..., holder=, expected_run_id=)` | the write gate moved from comparing against Hermes's run-id list to an `oc.db` lease |

The "duplicate claim gets rejected" guarantee **hasn't been lost**, only
the check moved to a new source: it used to ask "is the card already
running," now it asks "is the lease already held by someone else" -- same
guarantee, new authority.
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ -> brain-mcp root (so `import _paths` resolves)
import _paths  # noqa: F401,E402  (restructure: puts subdirectories on sys.path)

import backlog_backend as B  # noqa: E402
import card_mailbox as MAILBOX  # noqa: E402
import kanban_backlog_run as R  # noqa: E402
import kanban_tools as K  # noqa: E402
import run_outbox  # noqa: E402
import work_lease as LEASE  # noqa: E402

results = []
P, U = "smoke", "wi_basic"
BOARD = "%s/%s" % (P, U)


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    if not B.binary():
        print("⏭  SKIP selftest — 无 backlog 二进制(设 OC_BACKLOG_BIN 后可跑)")
        return 0
    d = tempfile.mkdtemp(prefix="oc-selftest-")
    os.environ["OC_MEMORY_ROOT"] = d
    os.environ["OC_LEASE_DB"] = os.path.join(d, "oc.db")

    import memory_space  # noqa: PLC0415
    B.register_memory_space(projects=memory_space.projects, units=memory_space.units,
                            unit_dir=memory_space.unit_dir)
    MAILBOX.register_card_backend(get_card=B.get_card, list_cards=B.list_cards,
                                  run_cli=B._cli, write_lock=B._WRITE_LOCK)
    R.register_run_plane(lease=LEASE, outbox=run_outbox)

    B.init_unit(P, U)
    graph = B.create_graph(P, U, [
        {"title": "实现 X 的后端接口", "body": "做 X 的 API", "assignee": "dev"},
        {"title": "部署上线并配回滚", "assignee": "devops"},
    ])
    check("[准备] 两张独立卡建成", graph.get("ok"), graph.get("error"))
    t1, t2 = graph["ids"]

    # --- pull ---
    ids = [c["id"] for c in K.list_ready(board=BOARD)["ready"]]
    check("list_ready 看到两张新 ready 卡(无依赖 → 直接 ready)",
          t1 in ids and t2 in ids, f"{len(ids)} ready")

    g = K.get(t1, board=BOARD)
    check("get 返回卡详情(title/assignee/body)",
          g.get("assignee") == "dev" and "X" in g.get("title", "") and g.get("body"))

    # --- claim (claiming = taking a lease, not writing the card to running) ---
    c = LEASE.acquire(BOARD, t1, "u1/cc-a", "run-1")
    check("领卡:拿到租约", c.get("ok"), str(c))
    check("★ 领卡**不改卡状态** —— 在飞是租约的事,不是卡上的字段",
          K.get(t1, board=BOARD)["status"] == "ready", K.get(t1, board=BOARD)["status"])
    c2 = LEASE.acquire(BOARD, t1, "u1/cc-b", "run-2")
    check("别的手重复领被拒(租约排他)", not c2.get("ok"), str(c2))

    # --- progress (comment -> NOTES edge) ---
    # card_mailbox takes (project, unit) as separate arguments, not the
    #    "<project>/<unit>" board slug -- it sits one layer below the
    #    execution domain, where "board" isn't even a concept.
    cm = MAILBOX.write_notes(P, U, t1, "u1/cc-a", "run-1", "进展:接口骨架完成,跑了测试")
    check("进展写进 NOTES 边", cm.get("ok"), str(cm))
    check("NOTES 可读回", "骨架" in (MAILBOX.edges(P, U, t1).get("NOTES") or ""))
    # The mailbox's write gate **raises** `WriteRefused`, it does not
    #    return `ok:False` -- unlike `kanban_tools`, which returns a
    #    rejection payload. This difference is itself worth pinning down:
    #    a caller that expects the wrong shape will either swallow the
    #    exception or wait forever for an `ok:False` that never comes.
    try:
        MAILBOX.write_notes(P, U, t1, "u1/cc-b", "run-2", "我不持有这张卡")
        refused = None
    except MAILBOX.WriteRefused as error:
        refused = str(error)
    check("★ 不持租约的手写不进 NOTES(信箱与卡共用同一个定序点)", refused, refused)

    # --- finish (two-phase: check the lease first, then write the card) ---
    cp = K.complete(t1, result="PR #123: 实现完成", summary="done", board=BOARD,
                    holder="u1/cc-a", expected_run_id="run-1")
    check("complete → done", cp.get("ok"), str(cp))
    check("done 后 status=done", K.get(t1, board=BOARD).get("status") == "done")
    check("★ 终态即时释放租约(别的手不必干等 TTL)", LEASE.held_by(BOARD, t1) is None)

    stale = K.complete(t1, result="我以为我还在做", board=BOARD,
                       holder="u1/cc-a", expected_run_id="run-1")
    check("★ 迟到的 complete 被拒(租约已释放 → 写不进来)",
          stale.get("ok") is False, str(stale))

    # --- blocked path ---
    LEASE.acquire(BOARD, t2, "u1/cc-a", "run-2")
    bk = K.block(t2, reason="等创始人确认部署窗口", board=BOARD,
                 holder="u1/cc-a", expected_run_id="run-2")
    check("block → blocked", bk.get("ok"), str(bk))
    check("blocked 后 status=blocked", K.get(t2, board=BOARD).get("status") == "blocked")

    # --- queue reflects state ---
    ids2 = [c["id"] for c in K.list_ready(board=BOARD)["ready"]]
    check("done/blocked 不再出现在 ready 队列", t1 not in ids2 and t2 not in ids2,
          f"{len(ids2)} ready")

    # --- list by status (a gap CC actually hit: blocked / all, not just ready) ---
    blocked_ids = [c["id"] for c in K.list_cards(status="blocked", board=BOARD)["cards"]]
    check("list_cards(status=blocked) 含被 block 的卡", t2 in blocked_ids, str(blocked_ids))
    done_ids = [c["id"] for c in K.list_cards(status="done", board=BOARD)["cards"]]
    check("list_cards(status=done) 含已完成的卡", t1 in done_ids, str(done_ids))
    all_ids = [c["id"] for c in K.list_cards(board=BOARD)["cards"]]
    check("list_cards()(全部)含两张卡", t1 in all_ids and t2 in all_ids, f"{len(all_ids)} cards")

    # --- error handling ---
    e = K.get("nope-does-not-exist", board=BOARD)
    check("get 未知卡返回 error 而非崩溃", "error" in e, str(e))

    # --- boards ---
    B.init_unit(P, "wi_other")
    slugs = set(K.boards()["boards"])
    check("boards() 列出两块单元板", {BOARD, "%s/wi_other" % P} <= slugs, str(sorted(slugs)))

    shutil.rmtree(d, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        return 1
    print("✅ brain-mcp 卡面基础环路:功能完整、语义正常。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
