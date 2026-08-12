"""selftest_backlog_backend -- the S4 card-semantics backend.

Tests four things, each mapped to a specific design criterion, not just "does it run":

  1. Reads do NOT require the binary -- direct parsing is what makes the 17ms/1000-card
     path possible; if reads secretly depended on the CLI, scanning across 50 projects
     would degrade back to 10.8 seconds.
  2. Writes MUST require the binary -- no silent degradation: a silently failing write
     path means a card looks like it landed when it actually didn't.
  3. Atomicity via compensation -- Backlog cards are created one at a time, so a crash
     partway through must leave drafts behind rather than polluting the board.
  4. Reconciliation (a second safety net) -- direct parsing vs. `--json` output, guarding
     the claim that "we own the parsing contract."

Without the `backlog` binary available, the parts of 1/3/4 that don't require writing
still run; the parts that do require it are skipped, with an explicit message saying so.
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402

import backlog_backend as B  # noqa: E402

results = []
PROJECT, UNIT = "demo", "wi_001-spike"


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌"), name, (" — " + str(detail)) if detail else "")


def skip(name, why):
    print("⏭ ", name, "—", why)


CARD = """---
id: TASK-7
title: 一张手写的卡
status: In Progress
assignee: []
dependencies: [TASK-1, TASK-2]
parent_task_id: TASK-0
milestone: MILESTONE-1
ordinal: 3000
secret_field: 不该被解析
---

## Description
<!-- SECTION:DESCRIPTION:BEGIN -->
正文
<!-- SECTION:DESCRIPTION:END -->

<!-- SECTION:FINDING:BEGIN -->
- 一条发现
<!-- SECTION:FINDING:END -->
"""


def main():
    tmp = tempfile.mkdtemp(prefix="oc-backlog-")
    os.environ["OC_MEMORY_ROOT"] = tmp

    # First wire up the memory-space location port. `backlog_backend` no longer
    #   imports memory_space directly (structural invariant 2: domains never import
    #   each other, cross-domain access only goes through a ref); location lookups
    #   are now injected instead. This file doesn't go through `app/wiring.py`, so
    #   it wires up its own copy here -- using the exact same implementations
    #   production wires up (the same three functions from `memory_space`), just
    #   performed by hand.
    import memory_space                                        # noqa: PLC0415
    B.register_memory_space(projects=memory_space.projects,
                            units=memory_space.units,
                            unit_dir=memory_space.unit_dir)

    # -- 1. reads don't require the binary ---------------------------------------
    bin_backup = os.environ.pop("OC_BACKLOG_BIN", None)
    path_backup = os.environ.get("PATH", "")
    os.environ["PATH"] = "/nonexistent"          # guarantees shutil.which can't find it
    try:
        check("[①] 无二进制时 binary() 返回 None(而不是抛)", B.binary() is None)
        tdir = B.tasks_dir(PROJECT, UNIT)
        os.makedirs(tdir, exist_ok=True)
        with open(os.path.join(tdir, "task-7 - 手写.md"), "w", encoding="utf-8") as fh:
            fh.write(CARD)

        card = B.parse_card(os.path.join(tdir, "task-7 - 手写.md"))
        check("[①] 无二进制也能解析卡(读不起进程)", card is not None)
        check("[①] 七个稳定字段解析正确",
              card["id"] == "TASK-7" and card["title"] == "一张手写的卡"
              and card["status"] == "In Progress" and card["dependencies"] == ["TASK-1", "TASK-2"]
              and card["parent_task_id"] == "TASK-0" and card["milestone"] == "MILESTONE-1"
              and card["ordinal"] == 3000, card)
        check("[①] ★ 只解析白名单字段(多解析一个 = 多一处会静默读错的地方)",
              "secret_field" not in card)
        check("[①] SECTION 被解析出来(S5 四条边靠它)",
              card["sections"].get("FINDING") == "- 一条发现"
              and card["sections"].get("DESCRIPTION") == "正文", list(card["sections"]))
        check("[①] 坏卡返回 None 不抛(一篇写坏的卡不该让整次板扫描崩掉)",
              B.parse_card(os.path.join(tdir, "不存在.md")) is None)
        check("[①] list_cards / get_card 可用",
              len(B.list_cards(PROJECT, UNIT)) == 1
              and B.get_card(PROJECT, UNIT, "task-7")["id"] == "TASK-7")

        # -- 2. writes require the binary: no silent degradation --------------------
        try:
            B.create_card(PROJECT, UNIT, "应该抛")
            check("[②] 无二进制时写路径**抛** BacklogUnavailable(不静默降级)", False)
        except B.BacklogUnavailable:
            check("[②] 无二进制时写路径**抛** BacklogUnavailable(不静默降级)", True)
    finally:
        os.environ["PATH"] = path_backup
        if bin_backup:
            os.environ["OC_BACKLOG_BIN"] = bin_backup

    # -- ready: DAG semantics are computed from dependencies, never stored directly --
    u2 = "wi_002-dag"
    d2 = B.tasks_dir(PROJECT, u2)
    os.makedirs(d2, exist_ok=True)
    for cid, status, deps in (("TASK-1", "Done", "[]"), ("TASK-2", "To Do", "[]"),
                              ("TASK-3", "To Do", "[TASK-1]"), ("TASK-4", "To Do", "[TASK-2]")):
        with open(os.path.join(d2, f"{cid.lower()} - c.md"), "w", encoding="utf-8") as fh:
            fh.write(f"---\nid: {cid}\ntitle: {cid}\nstatus: {status}\ndependencies: {deps}\n---\n")
    ready = {c["id"] for c in B.ready_cards(PROJECT, u2)}
    check("[ready] 依赖已 Done 的卡 ready;依赖未完成的不 ready",
          ready == {"TASK-2", "TASK-3"}, sorted(ready))

    # -- the section that requires the real binary -----------------------------------
    if not B.binary():
        skip("[②③④] 写 / 原子性 / 对账", "无 backlog 二进制(设 OC_BACKLOG_BIN 后可跑)")
        done()
        return

    u3 = "wi_003-live"
    r = B.init_unit(PROJECT, u3)
    check("[②] init_unit 成功且落在 unit 目录下", r["ok"] and os.path.isdir(B.tasks_dir(PROJECT, u3)),
          r.get("stderr"))
    check("[②] ★ 落点在中心 Memory,unit 目录里没有 .git(--no-git 生效)",
          not os.path.exists(os.path.join(B.backlog_dir(PROJECT, u3), "..", ".git")))

    c1 = B.create_card(PROJECT, u3, "上游卡", body="先做这个")
    check("[②] create_card 返回 id", c1.get("ok") and c1.get("id"), c1)
    c2 = B.create_card(PROJECT, u3, "下游卡", deps=[c1["id"]])
    check("[②] 带依赖建卡", c2.get("ok"), c2)
    got = B.get_card(PROJECT, u3, c2["id"])
    check("[②] 依赖边落进 frontmatter 且被解析出来",
          got and [d.lower() for d in got.get("dependencies") or []] == [c1["id"].lower()], got)

    e = B.edit_card(PROJECT, u3, c1["id"], status="Done")
    check("[②] edit_card 改状态", e["ok"], e.get("error"))
    check("[②] 改完之后下游卡变 ready(DAG 由依赖算)",
          {c["id"] for c in B.ready_cards(PROJECT, u3)} == {c2["id"]})

    # -- 3. atomicity: if all creates succeed, all become real cards; if it fails partway, drafts are left behind, never polluting the board --
    u4 = "wi_004-graph"
    B.init_unit(PROJECT, u4)
    g = B.create_graph(PROJECT, u4, [
        {"title": "A"}, {"title": "B"}, {"title": "C", "depends_on": [0, 1]}])
    check("[③] create_graph 三张卡全部建成并转正", g["ok"] and len(g["ids"]) == 3, g.get("error"))
    check("[③] 转正后 drafts 清空(没有残留)", B.list_drafts(PROJECT, u4) == [])
    cards = {c["id"]: c for c in B.list_cards(PROJECT, u4)}
    check("[③] 图上三张卡都在板面上", len(cards) == 3, sorted(cards))
    tail = cards.get(g["ids"][2])
    check("[③] 依赖边指向前两张(下标→id 的翻译正确)",
          tail and len(tail.get("dependencies") or []) == 2, tail)

    bad = B.create_graph(PROJECT, u4, [{"title": "D"}, {"title": ""}])
    check("[③] ★ 中途失败 → ok=False 且**报出已建的 staged**(不静默吞掉)",
          not bad["ok"] and bad.get("staged"), bad)
    check("[③] ★ 失败的那张图**没有污染板面**(残留是 draft,不是卡)",
          len(B.list_cards(PROJECT, u4)) == 3 and len(B.list_drafts(PROJECT, u4)) >= 1,
          "板面 %d 张 / drafts %d 张" % (len(B.list_cards(PROJECT, u4)), len(B.list_drafts(PROJECT, u4))))

    # -- 4. reconciliation: direct parsing vs. --json --------------------------------
    rec = B.reconcile(PROJECT, u3)
    check("[④] ★ 直接解析与 --json 零漂移(解析契约归我们了,这是那笔账的守卫)",
          rec.get("ok") is True, rec.get("drift") or rec.get("reason"))
    check("[④] --json 带 schemaVersion(版本化契约)", rec.get("schema_version") == 1, rec.get("schema_version"))

    shutil.rmtree(tmp, ignore_errors=True)
    done()


def done():
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ S4 卡语义后端:读不起进程、写不静默降级、整批建图有原子性补偿、解析与 --json 对账零漂移。")


if __name__ == "__main__":
    main()
