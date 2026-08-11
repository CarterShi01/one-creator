#!/usr/bin/env python3
"""Offline selftest for brain-mcp kanban tools — runs against an ISOLATED temp DB
(no container, no real board touched). Exercises the full loop CC will drive:
list_ready -> get -> claim -> comment -> complete, plus the block path.

Run:  OC_HERMES_SRC=vendor/hermes-agent python3 brain-mcp/selftest.py
      (selftest sets OC_HERMES_SRC to ../vendor/hermes-agent by default)
"""
import os
import sys
import tempfile
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
os.environ["OC_CARD_BACKEND"] = "hermes"  # noqa: E402 — ★ 本文件测的是 **Hermes 后端本身**
# (夹具是 `db_path=` / `kb.*`),所以显式钉后端,不跟随全局默认。ADR 0110 把默认翻成 backlog
# 之后这条是它继续有效的原因 —— Hermes 仍是回滚路径,它的闸不该随默认漂而失效。
# ⚠️ 必须在 `import kanban_tools` **之前**:那个开关在 import 期求值(模块末尾的条件 import *)。
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)
os.environ.setdefault("OC_HERMES_SRC", os.path.join(HERE, "..", "..", "vendor", "hermes-agent"))

import kanban_tools as K  # noqa: E402
from hermes_cli import kanban_db as kb  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    d = tempfile.mkdtemp()
    db = os.path.join(d, "kanban.db")
    conn = kb.connect(kb.Path(db))
    t1 = kb.create_task(conn, title="实现 X 的后端接口", assignee="dev", body="做 X 的 API")
    t2 = kb.create_task(conn, title="部署上线并配回滚", assignee="devops")
    conn.commit()
    conn.close()

    # --- pull ---
    r = K.list_ready(db_path=db)
    ids = [c["id"] for c in r["ready"]]
    check("list_ready 看到两张新 ready 卡", t1 in ids and t2 in ids, f"{len(ids)} ready")

    g = K.get(t1, db_path=db)
    check("get 返回卡详情(title/assignee/body)",
          g.get("assignee") == "dev" and "X" in g.get("title", "") and g.get("body"))

    # --- own ---
    c = K.claim(t1, db_path=db)
    check("claim: ready->running", c.get("ok") and c.get("status") == "running", str(c))
    c2 = K.claim(t1, db_path=db)
    check("重复 claim 被拒(幂等所有权)", not c2.get("ok"), str(c2))

    # --- progress ---
    cm = K.comment(t1, "进展:接口骨架完成,跑了测试", db_path=db)
    check("comment 写入审计", cm.get("ok") and cm.get("comment_id", 0) > 0)

    # --- finish ---
    cp = K.complete(t1, result="PR #123: 实现完成", summary="done", db_path=db)
    check("complete: running->done", cp.get("ok"))
    g2 = K.get(t1, db_path=db)
    check("done 后 status=done 且 result 落库",
          g2.get("status") == "done" and "PR #123" in (g2.get("result") or ""),
          g2.get("status"))
    check("comment 可读回", any("骨架" in cmt["body"] for cmt in g2.get("comments", [])))

    # --- blocked path ---
    K.claim(t2, db_path=db)
    bk = K.block(t2, reason="等创始人确认部署窗口", db_path=db)
    check("block: running->blocked", bk.get("ok"))
    g3 = K.get(t2, db_path=db)
    check("blocked 后 status=blocked", g3.get("status") == "blocked", g3.get("status"))

    # --- queue reflects state ---
    ids2 = [c["id"] for c in K.list_ready(db_path=db)["ready"]]
    check("done/blocked 不再出现在 ready 队列", t1 not in ids2 and t2 not in ids2,
          f"{len(ids2)} ready")

    # --- kanban_list by status (the gap CC hit: blocked / all, not just ready) ---
    blocked_ids = [c["id"] for c in K.list_cards(status="blocked", db_path=db)["cards"]]
    check("list_cards(status=blocked) 含被 block 的卡", t2 in blocked_ids, str(blocked_ids))
    done_ids = [c["id"] for c in K.list_cards(status="done", db_path=db)["cards"]]
    check("list_cards(status=done) 含已完成的卡", t1 in done_ids, str(done_ids))
    all_ids = [c["id"] for c in K.list_cards(db_path=db)["cards"]]
    check("list_cards()(全部)含两张卡", t1 in all_ids and t2 in all_ids, f"{len(all_ids)} cards")

    # --- error handling ---
    e = K.get("nope-does-not-exist", db_path=db)
    check("get 未知卡返回 error 而非崩溃", "error" in e, str(e))

    # --- kanban_boards (uses HERMES_KANBAN_HOME — isolated temp home) ---
    d2 = tempfile.mkdtemp()
    os.environ["HERMES_KANBAN_HOME"] = d2
    kb.create_board("smoke-a", name="Smoke A")
    kb.create_board("smoke-b")
    kb.set_current_board("smoke-a")
    bz = K.boards()
    slugs = {b["slug"] for b in bz["boards"]}
    check("boards() 列出新建 board + default", {"smoke-a", "smoke-b", "default"} <= slugs,
          str(sorted(slugs)))
    check("boards() current 标记 smoke-a",
          bz.get("current") == "smoke-a"
          and any(b["slug"] == "smoke-a" and b.get("current") for b in bz["boards"]),
          bz.get("current"))
    os.environ.pop("HERMES_KANBAN_HOME", None)
    shutil.rmtree(d2, ignore_errors=True)

    shutil.rmtree(d, ignore_errors=True)
    ok = sum(results)
    n = len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp kanban slice: functionally complete & sane.")


if __name__ == "__main__":
    main()
