#!/usr/bin/env python3
"""selftest_projection_board -- the board-projection egress gate.

This guards the outbound-shape layer only, and deliberately needs no Hermes: what's under test is the
pure function in `kernel/boundary/egress.py`, fed a hand-built `subgraph()` shape. That means it can
run on a bare machine (no hermes_cli, no kanban.db) without getting mixed in with the other selftests
that are guaranteed to fail for lack of dependencies.

Invariants guarded here:
  1. Positive case: graph nodes carry depth/run_id, edges are complete, board/root_id pass through.
  2. Legacy statuses get merged (todo/scheduled/triage -> ready, review -> blocked), and the original
     value never leaks through.
  3. An unknown status maps to `unknown` and must never silently fall back to ready (showing a done
     item as pending is far more dangerous than showing it as unknown).
  4. `truncated` passes through unchanged, and must be set true whenever nodes get cut by the limit.
  5. Dangling edges are dropped (both endpoints must exist in this graph, or the frontend ends up
     drawing a line pointing into nothing).
  6. Body content never leaves the boundary: a leak of any single body/comments/result/context field
     is a failure (metadata-only egress).
  7. None and [] carry different meanings: an unreachable source means None (the snapshot omits the
     key); an unknown root also means None, not an empty graph.
  8. Regression guard: `kanban_tools` must still export `subgraph` / `graph_roots`; `adapters.kanban`
     must remain read-only (no write-tool name may appear on it).

Exit code: 0 = all passed, 1 = at least one failure.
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


# -- 1. Positive case ---------------------------------------------------------
g = W.card_graph(_raw(
    [_card("c1", "running", 1, run_id="run_opaque", title="上游", assignee="dev"),
     _card("c9", "ready", 0)],
    links=[("c1", "c9")]))
check("正例 · board/root_id 透传", g["board"] == "demo" and g["root_id"] == "c9", repr(g)[:120])
check("正例 · 节点数与边数", len(g["cards"]) == 2 and g["links"] == [{"parent": "c1", "child": "c9"}])
n1 = next(c for c in g["cards"] if c["id"] == "c1")
check("正例 · depth/run_id/assignee 保真",
      n1["depth"] == 1 and n1["run_id"] == "run_opaque" and n1["assignee"] == "dev", repr(n1))
check("正例 · truncated 默认 False", g["truncated"] is False)

# -- 2. Status mapping (revised so the six production states are identities; only genuine legacy
#    values get merged) --------------------------------------------------------
# The old version merged triage/todo into ready -- that was done for a three-column simplification;
# a six-column board has to undo it.
ALIAS = {"triage": "triage", "todo": "todo", "ready": "ready", "running": "running",
         "blocked": "blocked", "done": "done", "archived": "archived",
         "scheduled": "todo", "review": "blocked"}
bad = {k: W.board_status(k) for k, v in ALIAS.items() if W.board_status(k) != v}
check("状态映射:六生产态恒等 + legacy 归并", not bad, f"错配: {bad}")
check("映射结果全在契约闭集内",
      all(W.board_status(k) in W.BOARD_CARD_STATUS for k in ALIAS),
      f"闭集={sorted(W.BOARD_CARD_STATUS)}")
check("大小写/空白不影响归并",
      W.board_status("  ReAdY ") == "ready" and W.board_status("REVIEW") == "blocked")

# -- 3. Unknown status must never fall back to ready (negative case) ---------
for weird in ("", None, "in-progress", "DONE-ish", "ready2", 42, "unknown"):
    got = W.board_status(weird)
    check(f"未知状态 {weird!r} → unknown", got == "unknown", f"实得 {got!r}")

# ── 4. truncated ────────────────────────────────────────────────────────────
check("truncated 原样出境", W.card_graph(_raw([_card("c1")], truncated=True))["truncated"] is True)
over = W.card_graph(_raw([_card(f"c{i}") for i in range(5)]), limit=3)
check("节点被 limit 砍 → truncated 置 True",
      len(over["cards"]) == 3 and over["truncated"] is True, repr(over)[:140])

# -- 5. Dangling edges get dropped (negative case) ----------------------------
dangling = W.card_graph(_raw([_card("c1"), _card("c9")],
                             links=[("c1", "c9"), ("cX", "c9"), ("c1", "cY")]))
check("悬空边被丢弃", dangling["links"] == [{"parent": "c1", "child": "c9"}], repr(dangling["links"]))

# -- 6. Body content never leaves the boundary (negative case: the backend supplies extra body
#    fields) ----------------------------------------------------------------
leaky = W.card_graph(_raw([_card("c1", body="机密正文", result="结论",
                                 comments=[{"author": "a", "body": "秘密"}],
                                 context="worker context")]))
blob = repr(leaky)
LEAK = ("机密正文", "结论", "秘密", "worker context", "body", "comments", "result", "context")
hit = [w for w in LEAK if w in blob]
check("正文字段不出境(构造式白名单)", not hit, f"泄漏: {hit}")

# -- 7. None and [] carry different meanings -----------------------------------
check("源不可达 → None(不是 [])", W.card_graphs(None) is None)
check("已知为空 → []", W.card_graphs([]) == [])
check("未知 root → None,不是空图", W.card_graph({"error": "unknown task cX"}) is None)
check("单图 None 透传", W.card_graph(None) is None)
check("一组图里取不到的那张被跳过,不填占位",
      W.card_graphs([_raw([_card("c1")]), {"error": "x"}, _raw([_card("c2")])]) is not None
      and len(W.card_graphs([_raw([_card("c1")]), {"error": "x"}, _raw([_card("c2")])])) == 2)


# -- 8. Regression guard: native exports + read-only adapter ------------------
def _read(basename):
    for root, dirs, files in os.walk(BRAIN):
        if "tests" in root.split(os.sep):
            continue
        if basename in files:
            return open(os.path.join(root, basename), encoding="utf-8").read()
    return ""


# Where this assertion looks has moved: `kanban_tools.py` has been reduced to a pure re-export, and
#    the real implementation now lives in two backend modules. Grepping for `def subgraph(` in its
#    own source text would go red forever -- that wouldn't mean the contract broke, it would mean
#    this gate was looking in the wrong place. `kanban_tools` does an unconditional `import *` from
#    both of those modules, so "defined in one of them" is equivalent to "exported on the facade."
kt = "\n".join(_read(f) for f in (
    "kanban_tools.py", "kanban_backlog_facade.py", "kanban_backlog_run.py"))
check("kanban_tools 仍导出 subgraph", "def subgraph(" in kt)
check("kanban_tools 导出 graph_roots(ADR 0083 新增)", "def graph_roots(" in kt)

ad = _read("kanban.py")
# `claim` / `sweep` were retired along with Hermes kanban, and keeping them in this table is
# deliberate: this gate exists to guarantee the read-only adapter never calls a write tool, and
# leaving the retired names in place is what catches someone casually reviving one.
WRITE_TOOLS = ("complete(", "block(", "claim(", "cancel(", "comment(", "sweep(")
wrote = [t for t in WRITE_TOOLS if re.search(r"K\.\w*" + re.escape(t), ad)]
check("adapters/kanban 仍是只读(不调任何写工具)", not wrote, f"发现写调用: {wrote}")
check("adapters/kanban 暴露 graph/graphs", "def graph(" in ad and "def graphs(" in ad)

snap = _read("snapshot.py")
check("snapshot 接入 board_graphs 源", 'sources["board_graphs"]' in snap)
check("board_graphs 源不可达时省略键(不是 [])",
      "if board_graphs is not None:" in snap, "必须走 is not None 判断")
check("snapshot 接入六列看板源", 'sources["boards_detail"]' in snap
      and "if boards_detail is not None:" in snap)
check("snapshot 接入 cron 源", 'sources["cron"]' in snap
      and "if cron_jobs is not None:" in snap)

cr = _read("cron_adapter.py")
check("cron 适配器只读(不含任何写动作)",
      not re.search(r"\b(create|delete|update|write|save|run_job|trigger)\s*\(", cr),
      "cron 写 = 改无人在环的定时指令(ADR 0082 §4 不可控面)")
check("cron 适配器经反腐层取 Hermes 包(不直 import cron)",
      "hermes_native.cron_jobs()" in cr and "from cron import" not in cr)
hn = _read("hermes_native.py")
check("hermes_native 持有 cron.jobs 的唯一 import", "from cron import jobs as _m" in hn)


# -- 9. Six-column board (revised to keep all 6 production states distinct, no more merging) --
COLS = ("triage", "todo", "ready", "running", "blocked", "done")
check("列序与 Hermes 上游 BOARD_COLUMNS 一致", W.BOARD_COLUMNS == COLS, str(W.BOARD_COLUMNS))
check("适配器列名与 egress 列名同一份(两处写死必漂)",
      all(f'"{c}"' in ad for c in COLS))
check("triage/todo **不再**被归并进 ready(归并会让『未分诊』与『已就绪』分不开)",
      W.board_status("triage") == "triage" and W.board_status("todo") == "todo")
check("archived 不成列(退场态)但保留为状态色",
      "archived" not in W.BOARD_COLUMNS and "archived" in W.BOARD_CARD_STATUS)
check("unknown 不成列(故障不该被做成常态)", "unknown" not in W.BOARD_COLUMNS)
for legacy, want in (("scheduled", "todo"), ("review", "blocked")):
    check(f"legacy {legacy} → {want}", W.board_status(legacy) == want)

_raw_board = {
    "board": "demo", "cursor": 7,
    "columns": {
        "triage": [{"id": "t1", "title": "待分诊", "status": "triage"}],
        "todo": [{"id": "t2", "title": "待办", "status": "scheduled"}],
        "ready": [{"id": "r1", "title": "就绪", "status": "ready", "current_run_id": None}],
        "running": [{"id": "n1", "title": "在跑", "status": "running",
                     "assignee": "dev", "run_id": "run_opaque", "body": "机密正文"}],
        "blocked": [{"id": "b1", "title": "阻塞", "status": "review"}],
        "done": [{"id": "d1", "title": "完成", "status": "done"}],
    },
    "recent_events": [{"id": 9, "card": "n1", "kind": "claimed", "created_at": 1}],
}
bd = W.board(_raw_board)
check("六列全出且列名齐", tuple(bd["columns"].keys()) == COLS, str(list(bd["columns"])))
check("board/cursor 透传", bd["board"] == "demo" and bd["cursor"] == 7)
check("卡的 run_id 原样透传(写动作守卫要用)",
      bd["columns"]["running"][0]["run_id"] == "run_opaque")
check("run_id 缺失 = None 不是 0", bd["columns"]["ready"][0]["run_id"] is None)
check("列内 legacy 状态被归并", bd["columns"]["todo"][0]["status"] == "todo"
      and bd["columns"]["blocked"][0]["status"] == "blocked")
check("看板卡正文不出境", "机密正文" not in repr(bd) and "body" not in repr(bd))
check("事件走既有白名单(payload 不出)", bd["recent_events"][0]["kind"] == "claimed")

over = W.board({"board": "b", "columns": {"ready": [{"id": f"c{i}"} for i in range(5)]}},
               per_column=3)
check("列被截断时如实上报 truncated",
      len(over["columns"]["ready"]) == 3 and over["truncated"]["ready"] is True)
check("未截断的列 truncated=False", over["truncated"]["done"] is False)
check("boards_detail:源不可达 → None", W.boards_detail(None) is None)
check("boards_detail:已知为空 → []", W.boards_detail([]) == [])


# -- 10. cron read-only projection: body content never leaves the boundary ----
_raw_job = {
    "id": "j1", "name": "每日反刍", "schedule": "0 3 * * *",
    "schedule_display": "每天 03:00", "enabled": True, "state": "idle",
    "next_run_at": 1900000000, "last_run_at": 1899990000, "last_status": "ok",
    "profile": "dev", "model": "tc-code", "provider": "lkeap",
    "skills": ["reflect"], "deliver": "lark", "repeat": True, "no_agent": False,
    "prompt": "这是会喂给大脑的自由文本指令",
    "script": "rm -rf /tmp/x",
    "workdir": "/home/hermes/.hermes/secret-dir",
    "toast_notifications": True,
}
cj = W.cron_job(_raw_job)
# Strip the legitimate existence-flag keys first, then check for leaks -- otherwise the substring
# "prompt" inside `has_prompt` would make this assertion pass for the wrong reason (a false positive
# in the test itself is worse than no test at all).
blob = repr({k: v for k, v in cj.items() if k not in ("has_prompt", "has_script")})
LEAK = ("这是会喂给大脑的自由文本指令", "rm -rf", "secret-dir",
        "prompt", "script", "workdir", "toast_notifications")
hit = [w for w in LEAK if w in blob]
check("★ cron 的 prompt/script 正文与 workdir 一律不出境(ADR 0082 §4)", not hit, f"泄漏: {hit}")
check("负例自证:未剥 has_* 时 'prompt' 确实出现过(防断言写空)",
      "prompt" in repr(cj), "若这条也不成立,说明上面那条根本没在检真东西")
check("只出存在性标志", cj["has_prompt"] is True and cj["has_script"] is True)
check("调度事实照常出", cj["schedule"] == "0 3 * * *" and cj["schedule_display"] == "每天 03:00")
check("时间戳被规范成 ISO", isinstance(cj["next_run_at"], str) and "T" in cj["next_run_at"])
check("disabled 压过一切(关掉的 job 不能显示成 idle)",
      W.cron_job({**_raw_job, "enabled": False})["state"] == "disabled")
check("未知 state → unknown,不猜", W.cron_job({"id": "x", "state": "曖昧"})["state"] == "unknown")
check("last_error 经 error_text 剥绝对路径",
      "/home/hermes" not in repr(W.cron_job({"id": "x", "last_error": "boom at /home/hermes/a.py"})))
check("cron 源不可达 → None(不是 [])", W.cron_jobs(None) is None)
check("cron 已知为空 → []", W.cron_jobs([]) == [])
check("cron state 闭集自洽",
      all(W.cron_state(s) in W.CRON_STATE for s in ("idle", "running", "failed", "", None)))

failed = _results.count(False)
print(f"\n{len(_results) - failed}/{len(_results)} passed")
sys.exit(1 if failed else 0)
