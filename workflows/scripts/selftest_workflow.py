#!/usr/bin/env python3
"""Offline selftest for OC workflow 定义层(ADR 0019)—— 确定性,临时 board,无网络无 spend。

验:① validate 抓漂移(role/skill/环/未知 input)② instantiate 展成 kanban DAG(卡/边/状态/v2 列)
③ HITL 人闸 sticky 性(父卡完成后 recompute_ready 不放行)+ 完整放行流(unblock→ready→done→下游放行)。

Run:  python3 workflows/scripts/selftest_workflow.py
"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))   # workflows/scripts
ROOT = os.path.dirname(os.path.dirname(HERE))        # repo root
os.environ.setdefault("OC_HERMES_SRC", os.path.join(ROOT, "vendor", "hermes-agent"))
sys.path.insert(0, HERE)                             # workflow.py 同目录
sys.path.insert(0, os.environ["OC_HERMES_SRC"])

# 临时 board(初始化 schema)
_db = os.path.join(tempfile.mkdtemp(prefix="oc-wf-"), "kanban.db")
os.environ["HERMES_KANBAN_DB"] = _db

try:
    from hermes_cli import kanban_db as kb  # noqa: E402
except ModuleNotFoundError:
    print("SKIP workflow Hermes integration: hermes_cli is unavailable on this host")
    sys.exit(0)

kb.connect(kb.Path(_db)).close()

import workflow as W  # noqa: E402
import kanban_tools as K  # noqa: E402
from workitem_service import WorkItemService  # noqa: E402
from workitem_store import WorkItemStore  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))


def st(conn, tid):
    row = conn.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()
    return row["status"] if row else None


ROLES, SKILLS = W.load_roster()

# ── ① validate 抓漂移 ──────────────────────────────────────────────────────
good = {
    "name": "t-good", "version": 1,
    "project_ref": "project://one-creator",
    "inputs": {"x": "X"},
    "tasks": [
        {"id": "a", "role": "dev", "prompt": "做 {{x}}"},
        {"id": "b", "role": "qa", "prompt": "测", "parents": ["a"]},
    ],
}
e, w = W.validate_workflow(good, ROLES, SKILLS, path="t-good.yaml")
check("validate 合法 wf 零错", not e, str(e))

bad_role = {"name": "t", "version": 1, "tasks": [{"id": "a", "role": "不存在角色", "prompt": "p"}]}
e, _ = W.validate_workflow(bad_role, ROLES, SKILLS)
check("validate 抓 role∉roster", any("roster" in x for x in e), str(e))

bad_skill = {"name": "t", "version": 1,
             "tasks": [{"id": "a", "role": "dev", "prompt": "p", "skills": ["不存在技能"]}]}
e, _ = W.validate_workflow(bad_skill, ROLES, SKILLS)
check("validate 抓 skill∉已声明", any("已声明能力" in x for x in e), str(e))

cycle = {"name": "t", "version": 1, "project_ref": "project://one-creator", "tasks": [
    {"id": "a", "role": "dev", "prompt": "p", "parents": ["b"]},
    {"id": "b", "role": "dev", "prompt": "p", "parents": ["a"]},
]}
e, _ = W.validate_workflow(cycle, ROLES, SKILLS)
check("validate 抓依赖环", any("环" in x for x in e), str(e))

bad_input = {"name": "t", "version": 1, "inputs": {},
             "tasks": [{"id": "a", "role": "dev", "prompt": "用 {{未声明}}"}]}
e, _ = W.validate_workflow(bad_input, ROLES, SKILLS)
check("validate 抓未声明 input 占位符", any("未声明的 input" in x for x in e), str(e))

dangling = {"name": "t", "version": 1,
            "tasks": [{"id": "a", "role": "dev", "prompt": "p", "parents": ["x"]}]}
e, _ = W.validate_workflow(dangling, ROLES, SKILLS)
check("validate 抓悬空 parent", any("不存在" in x for x in e), str(e))

# 真实样例必须过(防 sample 漂移)
sample_path = os.path.join(ROOT, "workflows", "weekly-competitor-research.yaml")
if os.path.isfile(sample_path):
    swf = W._load_yaml(sample_path)
    e, _ = W.validate_workflow(swf, ROLES, SKILLS, path=sample_path)
    check("仓库样例 weekly-competitor-research 校验通过", not e, str(e))

# ── ② instantiate 展成 DAG ─────────────────────────────────────────────────
# 形状:research(entry) → draft → review(gate:human) → publish  +  fanout 旁支 aux→draft
wf = {
    "name": "selftest-wf", "version": 2,
    "project_ref": "project://one-creator",
    "inputs": {"topic": "竞品"},
    "tasks": [
        {"id": "research", "role": "researcher", "skills": ["research"], "prompt": "查 {{topic}}"},
        {"id": "aux", "role": "researcher", "prompt": "旁路查 {{topic}}"},
        {"id": "draft", "role": "content-writer", "prompt": "写稿", "parents": ["research", "aux"]},
        {"id": "review", "role": "marketing-lead", "prompt": "审", "parents": ["draft"], "gate": "human"},
        {"id": "publish", "role": "social-media", "prompt": "发", "parents": ["review"]},
    ],
}
workitem_root = tempfile.mkdtemp(prefix="oc-wf-workitems-")
authorities = lambda: {
    "project_refs": {"project://one-creator"}, "goal_refs": set(),
    "role_refs": {"agent://%s" % role for role in ROLES}, "hand_refs": set(),
    "workflow_refs": {"workflow://selftest-wf"},
    "board_refs_by_project": {"project://one-creator": "kanban://one-creator"},
}
runtime = WorkItemService(WorkItemStore(root=workitem_root), authority_provider=authorities,
                          kanban=K)
# ★ 2026-08-11(ADR 0103 · G8):`create_with_root` 底下已是公民,要接运行期端口。
#   用 `app/wiring.wire_workitem_citizen(service=)` —— **线上与离线共用同一份接线**,
#   底料换成这份临时 store + 假看板。不另写一套:第二份接线会漂,
#   漂了之后测的就不是线上那条路(本轮 selftest_ledger / _workitem_api 都栽在这)。
import wiring as _WIRING  # noqa: E402
_WIRING.wire_workitem_citizen(service=runtime)
out = W.instantiate(wf, board="one-creator", run_id="rtest", workitems=runtime)
ids = out["tasks"]
actual_board = out["workitem"]["runtime"]["board_ref"][len("kanban://"):]
check("instantiate 建出 1 WorkItem root + 5 Cards", len(ids) == 5 and out["root"], str(out))
again = W.instantiate(wf, board="one-creator", run_id="rtest", workitems=runtime)
check("同 run-id 重试复用 WorkItem/root graph",
      again["deduped"] and again["root"] == out["root"] and again["tasks"] == ids,
      str(again))

with kb.connect_closing(board=actual_board) as conn:
    check("WorkItem root=todo(等待整图后唤醒)",
          st(conn, out["root"]) == "todo", st(conn, out["root"]))
    # 渲染:body 应替换了 {{topic}}
    rb = conn.execute("SELECT body FROM tasks WHERE id=?", (ids["research"],)).fetchone()["body"]
    check("inputs 渲染入 body", "竞品" in rb and "{{" not in rb, rb)
    # 状态派生
    check("entry(research) → ready", st(conn, ids["research"]) == "ready", st(conn, ids["research"]))
    check("entry(aux) → ready", st(conn, ids["aux"]) == "ready", st(conn, ids["aux"]))
    check("gated(draft) → todo", st(conn, ids["draft"]) == "todo", st(conn, ids["draft"]))
    check("gate(review) → blocked", st(conn, ids["review"]) == "blocked", st(conn, ids["review"]))
    check("gated(publish) → todo", st(conn, ids["publish"]) == "todo", st(conn, ids["publish"]))
    # assignee = role
    asg = conn.execute("SELECT assignee FROM tasks WHERE id=?", (ids["draft"],)).fetchone()["assignee"]
    check("assignee==role(content-writer)", asg == "content-writer", asg)
    # task_links:draft 的父 = research + aux
    pr = {r["parent_id"] for r in conn.execute(
        "SELECT parent_id FROM task_links WHERE child_id=?", (ids["draft"],)).fetchall()}
    check("依赖边 draft←{research,aux}", pr == {ids["research"], ids["aux"]}, str(pr))
    # v2 列已写
    row = conn.execute("SELECT workflow_template_id, current_step_key FROM tasks WHERE id=?",
                       (ids["review"],)).fetchone()
    check("v2 列 workflow_template_id 写入", row["workflow_template_id"] == "selftest-wf", row["workflow_template_id"])
    check("v2 列 current_step_key 写入", row["current_step_key"] == "review", row["current_step_key"])
    skills = conn.execute("SELECT skills FROM tasks WHERE id=?", (ids["research"],)).fetchone()["skills"]
    check("模板 skills 保留", json.loads(skills) == ["research"], skills)
    # gate sticky 标记
    check("gate 有 sticky blocked 事件", kb._has_sticky_block(conn, ids["review"]), "")

# ── ③ HITL 人闸 sticky 性 + 完整放行流 ─────────────────────────────────────
with kb.connect_closing(board=actual_board) as conn:
    # 完成 research+aux → recompute → draft 放行;完成 draft → review 的父全 done
    kb.complete_task(conn, ids["research"], summary="done")
    kb.complete_task(conn, ids["aux"], summary="done")
    kb.recompute_ready(conn, failure_limit=3)
    check("父全 done → draft 自动 todo→ready", st(conn, ids["draft"]) == "ready", st(conn, ids["draft"]))
    kb.complete_task(conn, ids["draft"], summary="done")
    kb.recompute_ready(conn, failure_limit=3)
    # ★关键:review 的父(draft)已 done,但 review 是 sticky 人闸 → 仍 blocked,不被放行
    check("★人闸:父 done 后 review 仍 blocked(sticky 不放行)",
          st(conn, ids["review"]) == "blocked", st(conn, ids["review"]))
    check("人闸下游 publish 仍 todo(被 gate 住)", st(conn, ids["publish"]) == "todo", st(conn, ids["publish"]))

    # 创始人放行:unblock → recompute → review 进 ready
    kb.unblock_task(conn, ids["review"])
    kb.recompute_ready(conn, failure_limit=3)
    check("创始人 unblock 后 review→ready", st(conn, ids["review"]) == "ready", st(conn, ids["review"]))
    # review 跑完 → publish 放行
    kb.complete_task(conn, ids["review"], summary="approved")
    kb.recompute_ready(conn, failure_limit=3)
    check("review done → publish 自动放行 ready", st(conn, ids["publish"]) == "ready", st(conn, ids["publish"]))
    kb.complete_task(conn, ids["publish"], summary="published")
    kb.recompute_ready(conn, failure_limit=3)
    check("全图 done → WorkItem root 唤醒 ready", st(conn, out["root"]) == "ready", st(conn, out["root"]))

graph = K.subgraph(out["root"], board=actual_board)
check("WorkItem dependency closure 包含 root + 全部模板 Cards",
      len(graph.get("cards") or []) == 6
      and {card["id"] for card in graph["cards"]} == set(ids.values()) | {out["root"]}, str(graph))
shutil.rmtree(workitem_root, ignore_errors=True)

# ── 汇总 ──────────────────────────────────────────────────────────────────
passed = sum(1 for _, ok, _ in results if ok)
for name, ok, detail in results:
    print(f"{'✅' if ok else '❌'} {name}" + (f"  — {detail}" if not ok and detail else ""))
print(f"\n== {passed}/{len(results)} checks passed ==")
if passed == len(results):
    print("✅ OC workflow 定义层(ADR 0019):validate 漂移门 + instantiate DAG + HITL 人闸 sticky 全 sound(offline)。")
sys.exit(0 if passed == len(results) else 1)
