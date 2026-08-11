#!/usr/bin/env python3
"""brain-mcp 卡面的**基础环路**红绿例 —— 隔离临时空间,不碰任何真板。

跑的是 CC 每天要走的那条:`list_ready → get → 领 → 记进展 → 收卡`,外加 block 路径。

## 2026-08-11:夹具从 Hermes 迁到新执行面(ADR 0112)

被测的**业务语义没变**,变的只有夹具与三个动作的落点:

| 原来(Hermes) | 现在(新执行面) | 为什么 |
|---|---|---|
| `kb.create_task` + `db_path=` | `B.init_unit` + `B.create_graph` | 卡的真相源换成 Backlog markdown(ADR 0110) |
| `K.claim`(ready→running) | `LEASE.acquire`(拿租约) | 「在飞」是**租约**的事,卡状态不变(ADR 0110 §⑨);`claim` 已删 |
| `K.comment` | `card_mailbox.write_notes` | 评论被四条边取代:进展→NOTES、发现→FINDING |
| `K.complete(...)` | `K.complete(..., holder=, expected_run_id=)` | 写闸从 Hermes 的 run-id 列比对换成 `oc.db` 租约(法则 2) |

「重复 claim 被拒」那条**没有丢**,只是判据换了源:原来问"卡是不是已经 running",
现在问"租约是不是已经在别人手上" —— 同一件事,新的权威。
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)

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

    # --- own(领 = 拿租约,不是把卡写成 running)---
    c = LEASE.acquire(BOARD, t1, "u1/cc-a", "run-1")
    check("领卡:拿到租约", c.get("ok"), str(c))
    check("★ 领卡**不改卡状态** —— 在飞是租约的事,不是卡上的字段",
          K.get(t1, board=BOARD)["status"] == "ready", K.get(t1, board=BOARD)["status"])
    c2 = LEASE.acquire(BOARD, t1, "u1/cc-b", "run-2")
    check("别的手重复领被拒(租约排他)", not c2.get("ok"), str(c2))

    # --- progress(评论 → NOTES 边)---
    # ⚠️ 卡信箱按 `(project, unit)` 取参,不是 `"<project>/<unit>"` 那个 board slug ——
    #    它在 execution 域的下面一层,那里没有"板"这个概念。
    cm = MAILBOX.write_notes(P, U, t1, "u1/cc-a", "run-1", "进展:接口骨架完成,跑了测试")
    check("进展写进 NOTES 边", cm.get("ok"), str(cm))
    check("NOTES 可读回", "骨架" in (MAILBOX.edges(P, U, t1).get("NOTES") or ""))
    # ⚠️ 信箱的写闸是**抛** `WriteRefused`,不是返回 `ok:False` —— 与 `kanban_tools`
    #    那边"返回拒绝 payload"不同。这条差异本身值得钉住:调用方按错的那种去接就会
    #    要么吞掉异常、要么等一个永远不来的 `ok:False`。
    try:
        MAILBOX.write_notes(P, U, t1, "u1/cc-b", "run-2", "我不持有这张卡")
        refused = None
    except MAILBOX.WriteRefused as error:
        refused = str(error)
    check("★ 不持租约的手写不进 NOTES(信箱与卡共用同一个定序点)", refused, refused)

    # --- finish(两段式:先判租约,再写卡)---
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

    # --- list by status(CC 撞过的缺口:blocked / all,不只 ready)---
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
