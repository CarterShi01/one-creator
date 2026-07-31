#!/usr/bin/env python3
"""selftest_projection_board — 看板面投影门(ADR 0083)。

守的是"出境形状"这一层,**不需要 Hermes**:被测的是 `gate/egress.py` 的纯函数,
喂进去的是手造的 `subgraph()` 形状。这样本机(无 hermes_cli / 无 kanban.db)也能跑,
不会混进那 11 个因缺依赖必失败的自测里。

守的不变量:
  1. 正例:图节点带 depth/run_id,边完整,board/root_id 透传。
  2. **legacy 状态被归并**(todo/scheduled/triage→ready · review→blocked),原值不泄漏。
  3. **未知状态 → `unknown`,绝不兜进 ready**(把 done 显示成待办比显示成 unknown 危险得多)。
  4. **`truncated` 原样出境**;节点被 limit 砍掉时也必须置 true。
  5. **悬空边被丢弃**(两端必须都在本图里,否则前端画出指向虚空的线)。
  6. **正文一律不出**:body/comments/result/context 任何一个字段泄漏即红(ADR 0062 metadata-only)。
  7. **None 与 [] 语义分开**:源不可达→None(snapshot 省略键);未知 root→None,不是空图。
  8. 反回归:`kanban_tools` 仍导出 `subgraph` / `graph_roots`;`adapters.kanban` 仍是**只读**
     (不得出现任何写工具名)。

退出码:0=全过 · 1=有失败。
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
import egress as W  # noqa: E402

_results = []


def check(name, ok, detail=""):
    _results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f"  -- {detail}" if detail else ""))


def _raw(cards, links=(), truncated=False, board="demo", root_id="c9"):
    return {"board": board, "root_id": root_id, "cards": list(cards),
            "links": [{"parent_id": p, "child_id": c} for p, c in links],
            "truncated": truncated}


def _card(cid, status="ready", depth=0, run_id=None, title="t", assignee=None, **extra):
    out = {"id": cid, "title": title, "assignee": assignee, "status": status,
           "run_id": run_id, "depth": depth}
    out.update(extra)
    return out


# ── 1. 正例 ──────────────────────────────────────────────────────────────────
g = W.card_graph(_raw(
    [_card("c1", "running", 1, run_id=77, title="上游", assignee="dev"),
     _card("c9", "ready", 0)],
    links=[("c1", "c9")]))
check("正例 · board/root_id 透传", g["board"] == "demo" and g["root_id"] == "c9", repr(g)[:120])
check("正例 · 节点数与边数", len(g["cards"]) == 2 and g["links"] == [{"parent": "c1", "child": "c9"}])
n1 = next(c for c in g["cards"] if c["id"] == "c1")
check("正例 · depth/run_id/assignee 保真",
      n1["depth"] == 1 and n1["run_id"] == 77 and n1["assignee"] == "dev", repr(n1))
check("正例 · truncated 默认 False", g["truncated"] is False)

# ── 2. legacy 状态归并 ───────────────────────────────────────────────────────
ALIAS = {"todo": "ready", "scheduled": "ready", "triage": "ready", "review": "blocked",
         "ready": "ready", "running": "running", "blocked": "blocked",
         "done": "done", "archived": "archived"}
bad = {k: W.board_status(k) for k, v in ALIAS.items() if W.board_status(k) != v}
check("legacy 状态归并到契约闭集", not bad, f"错配: {bad}")
check("归并后原值不泄漏",
      all(W.board_status(k) in W.BOARD_CARD_STATUS for k in ALIAS),
      f"闭集={sorted(W.BOARD_CARD_STATUS)}")
check("大小写/空白不影响归并",
      W.board_status("  ReAdY ") == "ready" and W.board_status("REVIEW") == "blocked")

# ── 3. 未知状态不得兜进 ready(负例) ─────────────────────────────────────────
for weird in ("", None, "in-progress", "DONE-ish", "ready2", 42, "unknown"):
    got = W.board_status(weird)
    check(f"未知状态 {weird!r} → unknown", got == "unknown", f"实得 {got!r}")

# ── 4. truncated ────────────────────────────────────────────────────────────
check("truncated 原样出境", W.card_graph(_raw([_card("c1")], truncated=True))["truncated"] is True)
over = W.card_graph(_raw([_card(f"c{i}") for i in range(5)]), limit=3)
check("节点被 limit 砍 → truncated 置 True",
      len(over["cards"]) == 3 and over["truncated"] is True, repr(over)[:140])

# ── 5. 悬空边被丢弃(负例) ──────────────────────────────────────────────────
dangling = W.card_graph(_raw([_card("c1"), _card("c9")],
                             links=[("c1", "c9"), ("cX", "c9"), ("c1", "cY")]))
check("悬空边被丢弃", dangling["links"] == [{"parent": "c1", "child": "c9"}], repr(dangling["links"]))

# ── 6. 正文一律不出(负例:底层多给了正文字段) ──────────────────────────────
leaky = W.card_graph(_raw([_card("c1", body="机密正文", result="结论",
                                 comments=[{"author": "a", "body": "秘密"}],
                                 context="worker context")]))
blob = repr(leaky)
LEAK = ("机密正文", "结论", "秘密", "worker context", "body", "comments", "result", "context")
hit = [w for w in LEAK if w in blob]
check("正文字段不出境(构造式白名单)", not hit, f"泄漏: {hit}")

# ── 7. None 与 [] 语义分开 ───────────────────────────────────────────────────
check("源不可达 → None(不是 [])", W.card_graphs(None) is None)
check("已知为空 → []", W.card_graphs([]) == [])
check("未知 root → None,不是空图", W.card_graph({"error": "unknown task cX"}) is None)
check("单图 None 透传", W.card_graph(None) is None)
check("一组图里取不到的那张被跳过,不填占位",
      W.card_graphs([_raw([_card("c1")]), {"error": "x"}, _raw([_card("c2")])]) is not None
      and len(W.card_graphs([_raw([_card("c1")]), {"error": "x"}, _raw([_card("c2")])])) == 2)


# ── 8. 反回归:native 导出 + adapter 只读 ────────────────────────────────────
def _read(basename):
    for root, dirs, files in os.walk(BRAIN):
        if "tests" in root.split(os.sep):
            continue
        if basename in files:
            return open(os.path.join(root, basename), encoding="utf-8").read()
    return ""


kt = _read("kanban_tools.py")
check("kanban_tools 仍导出 subgraph", "def subgraph(" in kt)
check("kanban_tools 导出 graph_roots(ADR 0083 新增)", "def graph_roots(" in kt)

ad = _read("kanban.py")
WRITE_TOOLS = ("complete(", "block(", "claim(", "cancel(", "comment(", "sweep(")
wrote = [t for t in WRITE_TOOLS if re.search(r"K\.\w*" + re.escape(t), ad)]
check("adapters/kanban 仍是只读(不调任何写工具)", not wrote, f"发现写调用: {wrote}")
check("adapters/kanban 暴露 graph/graphs", "def graph(" in ad and "def graphs(" in ad)

snap = _read("snapshot.py")
check("snapshot 接入 board_graphs 源", 'sources["board_graphs"]' in snap)
check("board_graphs 源不可达时省略键(不是 [])",
      "if board_graphs is not None:" in snap, "必须走 is not None 判断")

failed = _results.count(False)
print(f"\n{len(_results) - failed}/{len(_results)} passed")
sys.exit(1 if failed else 0)
