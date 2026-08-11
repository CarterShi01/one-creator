#!/usr/bin/env python3
"""手 → 卡的按-hand 路由(原以 ADR 0007「多脑」提出,ADR 0014 重构为:人驱动的手自己挑卡,
**不是自治同侪**)。

用真 roster 做 executor 映射 + 临时板跑 create→按 hand 挑卡→collect;再用一份临时 roster
证明 codex-hand 的角色路由到 codex 而不是 cc —— 即每只人驱动的手只列出
`assignee 角色.hand == 该执行体`的卡(经 `my_work` / `list_for_roles`)。

## 2026-08-11:夹具迁到新执行面(ADR 0112)

被测的是**跨脑路由语义**(`roles_for_executor` × `list_for_roles`),它与卡存在哪儿无关;
Hermes 只是当初的夹具。换成 `B.init_unit` + `K.create`,断言一字未动。
`K.claim` 那一步换成租约 —— 领卡在新执行面上是拿租约,不是把卡写成 running。
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)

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
    """一块空的单元板;返回 board slug。"""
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

    # ---- create → 按执行体收窄取活 → collect(临时板 + **真** roster)----
    board = _fixture("multibrain", "wi_a")
    c1 = K.create("实现登录接口", assignee="dev", board=board)
    c2 = K.create("审这个 PR", assignee="qa", board=board)
    check("create 落卡(dev)", c1.get("ok") and c1.get("id"), str(c1)[:60])
    cc_roles = TEAM.roles_for_executor("claude-code")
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

    # ---- 第二个脑:临时 roster 带 codex-hand 角色 → 各拉各的(CC/Codex 同级)----
    t = tempfile.mkdtemp()
    os.makedirs(os.path.join(t, "core"), exist_ok=True)   # roster 已归位 core/(team Step1-4)
    with open(os.path.join(t, "core", "roster.yaml"), "w", encoding="utf-8") as f:
        # v2 schema(ADR 0034;v1 顶层 hand 已下线)—— hand 落 labels,_load_roster 经 role_view 派生。
        f.write("axes: [hand, project]\n"
                "defaults: {labels: {hand: claude-code, project: \"*\"}}\n"
                "roles:\n"
                "  - {name: dev, labels: {hand: claude-code}}\n"
                "  - {name: codex-fixer, labels: {hand: codex}}\n"
                "  - {name: cto, labels: {hand: none}}\n")
    os.makedirs(os.path.join(t, "materialize", "compile"), exist_ok=True)   # ADR 0016:engines 移到 bridge/
    with open(os.path.join(t, "core", "hands.yaml"), "w", encoding="utf-8") as f:
        f.write("engines:\n  claude-code: {status: active}\n  codex: {status: planned}\n")
    os.environ["OC_TEAM_DIR"] = t
    check("role_executor(codex-fixer)=codex", TEAM.role_executor("codex-fixer") == "codex")
    check("roles_for_executor(codex)=[codex-fixer]",
          TEAM.roles_for_executor("codex") == ["codex-fixer"])
    check("roles_for_executor(claude-code) 含 dev 不含 codex-fixer",
          "dev" in TEAM.roles_for_executor("claude-code")
          and "codex-fixer" not in TEAM.roles_for_executor("claude-code"))

    board2 = _fixture("multibrain", "wi_b")
    K.create("CC 的活", assignee="dev", board=board2)
    K.create("Codex 的活", assignee="codex-fixer", board=board2)
    cc_titles = [c["title"] for c in
                 K.list_for_roles(TEAM.roles_for_executor("claude-code"), board=board2)["cards"]]
    cx_titles = [c["title"] for c in
                 K.list_for_roles(TEAM.roles_for_executor("codex"), board=board2)["cards"]]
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
