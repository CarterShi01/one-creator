#!/usr/bin/env python3
"""Hand -> card by-hand routing (originally proposed as the "multi-brain"
idea, later reworked into: human-driven hands pick their own cards,
**they are not autonomous peers**).

Uses a real roster to build the executor mapping, then runs
create -> pick-by-hand -> collect against a scratch board; a second
scratch roster then proves the codex-hand role routes to codex and not
cc -- i.e. each human-driven hand only lists cards where
`assignee role.hand == that executor` (via `my_work` / `list_for_roles`).

## Fixtures migrated to the new execution surface

What's under test is **cross-Hand routing semantics**
(`roles_for_hand` x `list_for_roles`), which has nothing to do with
where cards are stored; Hermes was only ever the original fixture. The
fixture was swapped to `B.init_unit` + `K.create` without changing a
single assertion. The `K.claim` step was swapped for a lease -- claiming
a card on the new execution surface means taking a lease, not writing
the card to running.
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ -> brain-mcp root (resolves import _paths)
import _paths  # noqa: F401,E402  (restructure: subdirectory added to sys.path)

import backlog_backend as B  # noqa: E402
import kanban_backlog_run as R  # noqa: E402
import kanban_tools as K  # noqa: E402
import run_outbox  # noqa: E402
import team_tools as TEAM  # noqa: E402
import work_lease as LEASE  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def _fixture(project, unit):
    """An empty unit board; returns the board slug."""
    B.init_unit(project, unit)
    return "%s/%s" % (project, unit)


def main():
    if not B.binary():
        print("⏭  SKIP selftest_multibrain — 无 backlog 二进制(设 OC_BACKLOG_BIN 后可跑)")
        return 0
    d = tempfile.mkdtemp(prefix="oc-multibrain-")
    os.environ["OC_MEMORY_ROOT"] = d
    os.environ["OC_LEASE_DB"] = os.path.join(d, "oc.db")

    import memory_space  # noqa: PLC0415
    B.register_memory_space(projects=memory_space.projects, units=memory_space.units,
                            unit_dir=memory_space.unit_dir)
    R.register_run_plane(lease=LEASE, outbox=run_outbox)

    # ---- create -> narrow pickup by executor -> collect (scratch board + **real** roster) ----
    board = _fixture("multibrain", "wi_a")
    c1 = K.create("实现登录接口", assignee="dev", board=board)
    c2 = K.create("审这个 PR", assignee="qa", board=board)
    check("create 落卡(dev)", c1.get("ok") and c1.get("id"), str(c1)[:60])
    cc_roles = TEAM.roles_for_hand("claude-code")
    mine = K.list_for_roles(cc_roles, board=board)
    ids = [c["id"] for c in mine["cards"]]
    check("claude-code my_work 拉到 dev+qa 卡", c1["id"] in ids and c2["id"] in ids,
          f"{mine['count']} cards")
    only_dev = K.list_for_roles(["dev"], board=board)
    check("list_for_roles([dev]) 只含 dev 卡",
          [c["id"] for c in only_dev["cards"]] == [c1["id"]])
    LEASE.acquire(board, c1["id"], "u1/cc-a", "run-1")
    K.complete(c1["id"], result="PR #1", board=board, holder="u1/cc-a", expected_run_id="run-1")
    ids2 = [c["id"] for c in K.list_for_roles(cc_roles, board=board)["cards"]]
    check("完成后 dev 卡不再在 my_work(闭环回流)", c1["id"] not in ids2, str(ids2))

    # ---- second brain: scratch roster with a codex-hand role -> each pulls its own (CC/Codex are peers) ----
    t = tempfile.mkdtemp()
    os.makedirs(os.path.join(t, "core"), exist_ok=True)   # roster now lives under core/ (team Step1-4)
    with open(os.path.join(t, "core", "roster.yaml"), "w", encoding="utf-8") as f:
        # v2 schema (the v1 top-level hand field has been retired) -- hand now lives under labels, and _load_roster derives it via role_view.
        f.write("axes: [hand, project]\n"
                "defaults: {labels: {hand: claude-code, project: \"*\"}}\n"
                "roles:\n"
                "  - {name: dev, labels: {hand: claude-code}}\n"
                "  - {name: codex-fixer, labels: {hand: codex}}\n"
                "  - {name: cto, labels: {hand: hermes}}\n")
    os.makedirs(os.path.join(t, "materialize", "compile"), exist_ok=True)   # engines moved to bridge/
    with open(os.path.join(t, "core", "hands.yaml"), "w", encoding="utf-8") as f:
        f.write("engines:\n  claude-code: {status: active}\n  codex: {status: planned}\n")
    os.environ["OC_TEAM_DIR"] = t
    check("role_hand(codex-fixer)=codex", TEAM.role_hand("codex-fixer") == "codex")
    check("roles_for_hand(codex)=[codex-fixer]",
          TEAM.roles_for_hand("codex") == ["codex-fixer"])
    check("roles_for_hand(claude-code) 含 dev 不含 codex-fixer",
          "dev" in TEAM.roles_for_hand("claude-code")
          and "codex-fixer" not in TEAM.roles_for_hand("claude-code"))

    board2 = _fixture("multibrain", "wi_b")
    K.create("CC 的活", assignee="dev", board=board2)
    K.create("Codex 的活", assignee="codex-fixer", board=board2)
    cc_titles = [c["title"] for c in
                 K.list_for_roles(TEAM.roles_for_hand("claude-code"), board=board2)["cards"]]
    cx_titles = [c["title"] for c in
                 K.list_for_roles(TEAM.roles_for_hand("codex"), board=board2)["cards"]]
    check("CC 只拉到 'CC 的活'", cc_titles == ["CC 的活"], str(cc_titles))
    check("Codex 只拉到 'Codex 的活'(同级、各拉各的)", cx_titles == ["Codex 的活"], str(cx_titles))
    os.environ.pop("OC_TEAM_DIR", None)
    shutil.rmtree(t, ignore_errors=True)
    shutil.rmtree(d, ignore_errors=True)

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        return 1
    print("✅ hand→card 路由:create→按 hand 挑卡→collect + CC/Codex 各挑各的(人驱动)sound.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
