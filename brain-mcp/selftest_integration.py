#!/usr/bin/env python3
"""REAL-integration test for the whole leverage loop — prepare → execute → feedback.

Unlike the unit selftests (which mock pieces), this wires the REAL modules together
against a REAL isolated temp kanban DB — only the ① LLM is avoided (stage_plan is the
structural entrance, no LLM). It proves the production code paths integrate:
  real plan_tools.stage_plan → real kb.decompose_triage_task (status machine) →
  real team_tools governance gate → real kanban_tools claim/comment/complete/block →
  real recompute_ready dependency promotion (ADR 0006 "complete auto-advances queue").

It is the closest verification possible WITHOUT docker / tailnet / a live CC.
No network, no spend, does NOT touch the live board.

Run:  python3 brain-mcp/selftest_integration.py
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

import plan_tools as PLAN          # noqa: E402
import kanban_tools as K           # noqa: E402  (real claim/comment/complete/block)
import team_tools as TEAM          # noqa: E402  (real governance)
from hermes_cli import kanban_db as kb  # noqa: E402

OFF = {"kanban": {"dispatch_in_gateway": False}, "model": {"base_url": "http://cli-proxy-api:8317/v1"}}
results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def status_of(db, tid):
    with kb.connect_closing(kb.Path(db)) as c:
        t = kb.get_task(c, tid)
        return t.status if t else None


def main():
    d = tempfile.mkdtemp()
    db = os.path.join(d, "kanban.db")
    kb.connect(kb.Path(db)).close()

    # ── PREPARE (在场入口 stage_plan): CC-shaped plan → staged + gated, real kb ──
    sp = PLAN.stage_plan([
        {"title": "实现搜索的纯函数", "body": "全文搜索 + 单测", "assignee": "dev", "depends_on": []},
        {"title": "评审搜索实现", "body": "code review", "assignee": "qa", "depends_on": [0]},
        {"title": "上线部署到生产并重启服务", "body": "deploy prod", "assignee": "dev", "depends_on": [1]},
    ], goal="加全文搜索并上线", cfg=OFF, db_path=db)
    ids = {c["id"]: c for c in (sp.get("staged", []) + sp.get("gated", []) + sp.get("pending_gated", []))}
    by_title = {c["title"]: cid for cid, c in ids.items()}
    impl = by_title.get("实现搜索的纯函数")
    review = by_title.get("评审搜索实现")
    deploy = by_title.get("上线部署到生产并重启服务")
    check("stage_plan 落了 3 张卡", len([impl, review, deploy]) == 3 and all([impl, review, deploy]), str(sp["counts"]))
    check("impl 卡 ready(无依赖,进 staged)", status_of(db, impl) == "ready", status_of(db, impl))
    check("review 卡 todo(依赖 impl)", status_of(db, review) == "todo", status_of(db, review))
    check("deploy 卡 todo(依赖 review)+ pending_gated 留痕", status_of(db, deploy) == "todo"
          and any(c["id"] == deploy for c in sp.get("pending_gated", [])), str(sp["counts"]))

    # ── EXECUTE + FEEDBACK (主厨边做边写,real kanban_tools) ──
    c1 = K.claim(impl, db_path=db)
    check("claim impl → running(主厨拿卡)", c1.get("ok") and status_of(db, impl) == "running", str(c1))
    cm = K.comment(impl, "进展:纯函数 + 单测完成", db_path=db)
    check("comment 写进审计", cm.get("ok"))
    cp = K.complete(impl, result="PR #1: 搜索纯函数", db_path=db)
    check("complete impl → done", cp.get("ok") and status_of(db, impl) == "done", status_of(db, impl))
    # ★ ADR 0006 Q2 核心:complete 内部 recompute_ready 自动放行下游 —— review 应自动变 ready
    check("★ 完成自动推进:review 由 todo→ready(无需自动驾驶)", status_of(db, review) == "ready", status_of(db, review))

    K.claim(review, db_path=db)
    K.complete(review, result="LGTM", db_path=db)
    check("complete review → done", status_of(db, review) == "done")
    # 现在 deploy(撞门卡)的依赖都完成 → 它自动变 ready
    check("deploy 依赖完成 → 自动 ready", status_of(db, deploy) == "ready", status_of(db, deploy))

    # ── 诚实暴露已知局限(pending_gated → promote 缺口)──
    # deploy 在 stage 时是 todo,只评论留痕、没 sticky-block;现在它 ready 了,**没有任何东西自动拦它**。
    # 这正是 ADR 0006 记的局限:promote-time 需要再门控。验证"信号还在 + 手动门控有效"。
    gc = TEAM.governance_check("上线部署到生产并重启服务")
    check("缺口可见:deploy 现 ready 但 governance 仍判它撞门(信号在)", gc.get("blocked") is True, str(gc.get("gates")))
    bk = K.block(deploy, reason="上线硬门:promote 后手动拦,等创始人 YES", db_path=db)
    check("promote-time 手动 block 有效 → blocked", bk.get("ok") and status_of(db, deploy) == "blocked", str(bk))
    with kb.connect_closing(kb.Path(db)) as c:
        check("且是 sticky(真 block_task)", kb._has_sticky_block(c, deploy) is True)

    # ── 看板全局态(创始人/① 只读看得到)──
    with kb.connect_closing(kb.Path(db)) as c:
        allcards = {t.id: t.status for t in kb.list_tasks(c, limit=100)}
    check("终态:impl/review=done, deploy=blocked",
          allcards.get(impl) == "done" and allcards.get(review) == "done" and allcards.get(deploy) == "blocked",
          str({impl: allcards.get(impl), review: allcards.get(review), deploy: allcards.get(deploy)}))

    import shutil
    shutil.rmtree(d, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ 真集成:prepare→execute→feedback 全链在真 kb 上跑通(complete 自动推进队列已验);"
          "并实证了 pending_gated→promote 的已知缺口 + promote-time 手动门控有效。")


if __name__ == "__main__":
    main()
