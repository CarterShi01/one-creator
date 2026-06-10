#!/usr/bin/env python3
"""Offline selftest for brain-mcp plan tools (#1 prepare-only leverage glue).

Runs against an ISOLATED temp kanban DB + an INJECTED decomposer that uses the REAL
staging primitives (kb.decompose_triage_task / kb.specify_triage_task) so it mirrors
production statuses (todo + recompute_ready, not a convenient fiction). No aux LLM,
no network, no spend.

Proves the critic-found issues are handled:
  (A) REFUSES under a live dispatcher; creates nothing.
  (B) gate uses REAL sticky block_task that SURVIVES recompute_ready.
  (C2) fanout=false (single-card goal) is still gated (not skipped).
  (C3) only THIS goal's cards are touched — a pre-existing unrelated card is untouched.
  (M3) prepare-only: nothing is executed (no card left running).
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

_cands = [os.environ.get("OC_HERMES_SRC"),
          os.path.join(HERE, "..", "vendor", "hermes-agent"),
          os.path.join(HERE, "..", "..", "one-creator", "vendor", "hermes-agent")]
_src = next((c for c in _cands if c and os.path.exists(os.path.join(c, "hermes_cli"))), None)
if not _src:
    print("⚠ hermes_cli (vendor) not found — set OC_HERMES_SRC. Skipping (not a failure).")
    sys.exit(0)
os.environ["OC_HERMES_SRC"] = _src
sys.path.insert(0, _src)

import plan_tools as P  # noqa: E402
from hermes_cli import kanban_db as kb  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


DISPATCHER_OFF = {"kanban": {"dispatch_in_gateway": False},
                  "model": {"base_url": "http://cli-proxy-api:8317/v1"}}
DISPATCHER_ON = {"kanban": {"dispatch_in_gateway": True}}


class _O:  # stand-in for DecomposeOutcome
    def __init__(self, ok, reason, fanout, child_ids):
        self.ok, self.reason, self.fanout, self.child_ids = ok, reason, fanout, child_ids


def main():
    d = tempfile.mkdtemp()
    db = os.path.join(d, "kanban.db")
    kb.connect(kb.Path(db)).close()  # init schema
    created = {}

    # REAL staging via decompose_triage_task: child 0,1 parent-free → ready;
    # child 2 depends on child 1 → stays todo. Mirrors production exactly.
    def fake_decompose(triage_id):
        with kb.connect_closing(kb.Path(db)) as conn:
            ids = kb.decompose_triage_task(
                conn, triage_id, root_assignee="cto", children=[
                    {"title": "上线部署到生产并重启服务", "body": "deploy 到 production 并重启",
                     "assignee": "dev", "parents": []},
                    {"title": "实现 X 的纯函数", "body": "全文搜索纯函数 + 单测",
                     "assignee": "dev", "parents": []},
                    {"title": "删库迁移:drop 旧表", "body": "删除旧数据库表并迁移",
                     "assignee": "dev", "parents": [1]},
                ], auto_promote=True)
        created["gated"], created["normal"], created["dep_gated"] = ids
        return _O(True, "fanout", True, ids)

    # --- (A) dispatcher-on → REFUSE, do nothing ---
    r = P.prepare_goal("做个 X 功能并上线", cfg=DISPATCHER_ON, db_path=db, decompose_fn=fake_decompose)
    check("dispatcher 在线 → 拒绝", r.get("refused") is True, str(r.get("reason", ""))[:36])
    check("拒绝时不建任何卡", not created, f"created={created}")
    check("拒绝给出决策(关 dispatch_in_gateway)", "dispatch_in_gateway" in r.get("decision", ""))

    # --- pre-existing UNRELATED gated card on the board (must stay untouched: C3) ---
    with kb.connect_closing(kb.Path(db)) as conn:
        unrelated = kb.create_task(conn, title="无关任务:部署上线别的服务",
                                   body="deploy something else", assignee="dev")

    # --- (B) dispatcher-off → prepare + gate (REAL staging) ---
    r2 = P.prepare_goal("给 notebook 加全文搜索并上线", cfg=DISPATCHER_OFF, db_path=db,
                        decompose_fn=fake_decompose)
    check("dispatcher 关 → 走流程", not r2.get("refused") and "triage_id" in r2, str(r2)[:48])
    check("撞门卡=1(上线 ready)", r2["counts"]["gated"] == 1, str(r2["counts"]))
    check("非门卡=1(纯函数 ready→staged)", r2["counts"]["staged"] == 1, str(r2["counts"]))
    check("依赖未就绪撞门卡=1(删库 todo→pending_gated)", r2["counts"]["pending_gated"] == 1, str(r2["counts"]))
    g = r2["gated"][0] if r2["gated"] else {}
    check("撞门卡命中 改运行栈/上线", "改运行栈/上线" in g.get("gates", []), str(g.get("gates")))
    check("撞门卡 blocked=True", g.get("blocked") is True)
    pg = r2["pending_gated"][0] if r2["pending_gated"] else {}
    check("pending 卡命中 删数据/不可逆迁移", "删数据/不可逆迁移" in pg.get("gates", []), str(pg.get("gates")))

    # --- (C3) the unrelated card was NOT touched ---
    with kb.connect_closing(kb.Path(db)) as conn:
        u = kb.get_task(conn, unrelated)
        u_comments = kb.list_comments(conn, unrelated)
    check("C3:无关卡未被 block(仍 ready)", u.status == "ready", u.status)
    check("C3:无关卡未被评论", len(u_comments) == 0, f"{len(u_comments)} comments")

    # --- (B) sticky block SURVIVES recompute_ready ---
    with kb.connect_closing(kb.Path(db)) as conn:
        kb.recompute_ready(conn)
        gated_after = kb.get_task(conn, created["gated"]).status
        normal_after = kb.get_task(conn, created["normal"]).status
        sticky = kb._has_sticky_block(conn, created["gated"])
    check("撞门卡 recompute 后仍 blocked(sticky)", gated_after == "blocked", gated_after)
    check("_has_sticky_block=True(真 block_task)", sticky is True)
    check("非门卡仍 ready", normal_after == "ready", normal_after)

    # --- (M3) prepare-only: NOTHING executed (no card left running) ---
    with kb.connect_closing(kb.Path(db)) as conn:
        statuses = [kb.get_task(conn, i).status for i in created.values()]
    check("M3:无卡处于 running(未执行)", "running" not in statuses, str(statuses))

    # --- (C2) fanout=false single-card goal is still gated (not skipped) ---
    def fake_specify(triage_id):
        with kb.connect_closing(kb.Path(db)) as conn:
            kb.specify_triage_task(conn, triage_id, title="上线部署生产环境",
                                   body="deploy to production")
        return _O(True, "specified", False, None)

    r3 = P.prepare_goal("上线部署生产环境", cfg=DISPATCHER_OFF, db_path=db, decompose_fn=fake_specify)
    check("C2:fanout=false 被识别", r3.get("fanout") is False, str(r3.get("fanout")))
    _applied = r3["counts"]["gated"] + r3["counts"]["pending_gated"]
    check("C2:单卡撞门被门控、未跳过(不进 staged)",
          _applied == 1 and r3["counts"]["staged"] == 0, str(r3["counts"]))

    # --- decompose failure surfaces as error (C1 symptom) ---
    r4 = P.prepare_goal("x", cfg=DISPATCHER_OFF, db_path=db,
                        decompose_fn=lambda tid: _O(False, "unknown task id", False, None))
    check("decompose 失败→error(不静默)", "error" in r4, str(r4)[:40])

    # --- engine-① guard ---
    check("①-guard 抓 Anthropic", P.engine_one_status({"model": {"base_url": "https://api.anthropic.com"}})[0] is False)
    check("①-guard 放行 router", P.engine_one_status(DISPATCHER_OFF)[0] is True)

    check("空目标→error", "error" in P.prepare_goal("", cfg=DISPATCHER_OFF, db_path=db))

    # --- stage_plan (在场入口): CC-provided plan staged + gated, NO ① call ---
    sp = P.stage_plan([
        {"title": "实现 X 的纯函数", "body": "全文搜索纯函数+单测", "assignee": "dev", "depends_on": []},
        {"title": "上线部署到生产并重启服务", "body": "deploy prod", "assignee": "dev", "depends_on": [0]},
    ], goal="加全文搜索并上线", cfg=DISPATCHER_OFF, db_path=db)
    check("stage_plan 走流程(不绕①)", not sp.get("refused") and "triage_id" in sp, str(sp)[:40])
    check("stage_plan 撞门卡被门控", (sp["counts"]["gated"] + sp["counts"]["pending_gated"]) == 1, str(sp["counts"]))
    check("stage_plan dispatcher-on 也拒绝",
          P.stage_plan([{"title": "x"}], cfg=DISPATCHER_ON, db_path=db).get("refused") is True)
    check("stage_plan 空 subtasks→error", "error" in P.stage_plan([], cfg=DISPATCHER_OFF, db_path=db))

    import shutil
    shutil.rmtree(d, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp plan slice (#1): dispatcher-guard + scoped sticky HITL gate "
          "(survives recompute) + fanout=false + no-execute — all verified.")


if __name__ == "__main__":
    main()
