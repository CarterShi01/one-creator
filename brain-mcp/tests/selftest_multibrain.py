#!/usr/bin/env python3
"""Offline selftest for hand→card routing by `hand` (formerly framed as ADR 0007 multi-brain;
reframed by ADR 0014: human-driven hands pick their own cards, NOT autonomous peers).
Real roster for executor mapping; temp board for create→list→complete; a temp roster proves a
codex-hand role routes to codex, not cc — i.e. each human-driven hand lists only the cards whose
assignee-role.hand == that executor (via my_work / list_for_roles)."""
import os
import sys
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
os.environ["OC_CARD_BACKEND"] = "hermes"  # noqa: E402 — ★ 本文件测的是 **Hermes 后端本身**
# (夹具是 `db_path=` / `kb.*`),所以显式钉后端,不跟随全局默认。ADR 0110 把默认翻成 backlog
# 之后这条是它继续有效的原因 —— Hermes 仍是回滚路径,它的闸不该随默认漂而失效。
# ⚠️ 必须在 `import kanban_tools` **之前**:那个开关在 import 期求值(模块末尾的条件 import *)。
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)
os.environ.setdefault("OC_HERMES_SRC", os.path.join(HERE, "..", "..", "vendor", "hermes-agent"))
import kanban_tools as K  # noqa: E402
import team_tools as TEAM  # noqa: E402
from hermes_cli import kanban_db as kb  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    # ---- create → executor-scoped pull → complete (temp board, REAL roster) ----
    d = tempfile.mkdtemp()
    db = os.path.join(d, "kanban.db")
    kb.connect(kb.Path(db)).close()
    c1 = K.create("实现登录接口", assignee="dev", db_path=db)
    c2 = K.create("审这个 PR", assignee="qa", db_path=db)
    check("create 落卡(dev)", c1.get("ok") and c1.get("id"), str(c1)[:60])
    cc_roles = TEAM.roles_for_executor("claude-code")
    mine = K.list_for_roles(cc_roles, db_path=db)
    ids = [c["id"] for c in mine["cards"]]
    check("claude-code my_work 拉到 dev+qa 卡", c1["id"] in ids and c2["id"] in ids,
          f"{mine['count']} cards")
    only_dev = K.list_for_roles(["dev"], db_path=db)
    check("list_for_roles([dev]) 只含 dev 卡",
          [c["id"] for c in only_dev["cards"]] == [c1["id"]])
    K.claim(c1["id"], db_path=db)
    K.complete(c1["id"], result="PR #1", db_path=db)
    ids2 = [c["id"] for c in K.list_for_roles(cc_roles, db_path=db)["cards"]]
    check("完成后 dev 卡不再在 my_work（闭环回流）", c1["id"] not in ids2)
    shutil.rmtree(d, ignore_errors=True)

    # ---- 第二个脑:临时 roster 带 codex-hand 角色 → 各拉各的(CC/Codex 同级) ----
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

    d2 = tempfile.mkdtemp()
    db2 = os.path.join(d2, "kanban.db")
    kb.connect(kb.Path(db2)).close()
    K.create("CC 的活", assignee="dev", db_path=db2)
    K.create("Codex 的活", assignee="codex-fixer", db_path=db2)
    cc_titles = [c["title"] for c in
                 K.list_for_roles(TEAM.roles_for_executor("claude-code"), db_path=db2)["cards"]]
    cx_titles = [c["title"] for c in
                 K.list_for_roles(TEAM.roles_for_executor("codex"), db_path=db2)["cards"]]
    check("CC 只拉到 'CC 的活'", cc_titles == ["CC 的活"], str(cc_titles))
    check("Codex 只拉到 'Codex 的活'(同级、各拉各的)", cx_titles == ["Codex 的活"], str(cx_titles))
    os.environ.pop("OC_TEAM_DIR", None)
    shutil.rmtree(t, ignore_errors=True)
    shutil.rmtree(d2, ignore_errors=True)

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp hand→card 路由:create→按 hand 挑卡→complete + CC/Codex 各挑各的(人驱动)sound.")


if __name__ == "__main__":
    main()
