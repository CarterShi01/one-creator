"""brain-mcp · declare_api — 声明层写工具(ADR 0072 补 0071 在隧道路径上的缺口)。

**为什么需要它**:ADR 0071 裁定功能对等、让公网能建 project / 改 team 声明,但那条链路是
「公网 → bus 意图 → dumper/apply.py」。ADR 0072 把主路换成隧道直调 brain-mcp 之后,
这两个能力**在 MCP 工具面上并不存在** —— brain-mcp 有 memory_write / squad_set / team_commit,
唯独没有"建项目"和"改 team 声明"。不补,0071 的对等在新主路上就落空了。

**不重写实现**:两个工具直接调 `dumper/apply.py` 的 `_apply_project` / `_apply_team` ——
那里已经有全部该有的东西(声明层落盘 · category/division 值域对账 · exposure 单向门保护 ·
team 改动过 validate_roster 否则整文件回滚 · 保留注释的文本手术 · 派生视图重生)。
bus 路径与隧道路径**共用同一份 applier**,两条路不可能漂移。

座舱面工具(改的是团队与项目名册,属治理动作,不进手面失明集)。
"""
from __future__ import annotations   # 注解延迟求值 → 无 mcp 的 selftest 也能 import

import os
import sys

try:
    from mcp.server.fastmcp import Context
except ModuleNotFoundError:          # selftest 环境无 mcp
    Context = object

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))   # intent/control → intent → brain-mcp → repo


def _appliers():
    """惰性接 dumper(它自带 _bootstrap)。返回 (apply 模块, intents 模块)。"""
    d = os.path.join(_REPO, "dumper")
    if d not in sys.path:
        sys.path.insert(0, d)
    import _bootstrap  # noqa: F401
    import apply as A
    import intents as I
    return A, I


def project_upsert(slug, description, title=None, category=None, division=None,
                   goals=None, intent_id=None):
    """建/改一个项目声明 → `project/core/<slug>.yaml`(ADR 0069 声明层,在 git 里)。

    幂等 upsert。**exposure 不可由本工具设** —— 它是数据 scope 的单向门,只能创始人在私域改
    (ADR 0071 §4);已存在项目的 exposure 原样保留。

    `goals` = 该项目服务哪些目标(多对多,ADR 0073)。**新建项目必填** ——
    每个项目至少挂 1 个 active 目标,无主项目 = 注意力黑洞(不变式 9)。
    改已有项目时不给则保留原值。
    """
    A, I = _appliers()
    it = I.validate({
        "id": intent_id or "mcp-project", "target": "project", "op": "upsert",
        "slug": slug, "title": title, "category": category, "division": division,
        "goals": goals, "content": description,
    })
    return A._apply_project(it)


def team_upsert(scope, name, body, intent_id=None):
    """建/改一条 team 声明。scope=resource → resources.yaml;scope=role → roster.yaml。

    `body` = 该条目的 YAML 映射体(**不含 name**,name 从参数来)。
    写入后跑 `validate_roster.py`,**红则整文件回滚并报错** —— 安全不靠"不让写",
    靠既有的 as-code 闸(ADR 0071 §五二)。
    """
    A, I = _appliers()
    it = I.validate({
        "id": intent_id or "mcp-team", "target": "team", "op": "upsert",
        "scope": scope, "slug": name, "content": body,
    })
    return A._apply_team(it)


def goal_upsert(slug, why, title=None, horizon=None, success=None, intent_id=None):
    """建/改一个目标声明 → `goal/core/goals.yaml`(ADR 0073,注意力配额的真相源)。

    幂等 upsert。**`budget` 与 `status` 不可由本工具设 —— 签名里根本没有这两个参数。**
    理由(Goodhart):`project-learner` 被考核的核心产出是「错配度 = |实际份额 − budget|」,
    如果 agent 能改 budget,就能通过调配额让错配自动消失,整个诊断退化成噪声。
    **指标不能被被测者修改。** 与 `project_upsert` 不许设 `exposure`(单向门)同一条纪律:
    **它们都是控制器,不是数据**,只能创始人在私域手改。

    新建条目一律落 `budget: 0` / `status: paused`(空壳,不参与配额计算),
    要激活得创始人手改 —— 漏配的后果保守而非污染指标。
    """
    A, I = _appliers()
    it = I.validate({
        "id": intent_id or "mcp-goal", "target": "goal", "op": "upsert",
        "slug": slug, "title": title, "horizon": horizon, "success": success,
        "content": why,
    })
    return A._apply_goal(it)


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def project_upsert_tool(slug: str, description: str, title: str | None = None,
                                  category: str | None = None, division: str | None = None,
                                  goals: list[str] | None = None,
                                  ctx: Context | None = None) -> dict:
        """建/改项目声明(project/core/<slug>.yaml)。exposure 不可由此设(单向门,私域改)。
        goals = 服务哪些目标(多对多);**新建项目必填**,无主项目 = 注意力黑洞(ADR 0073)。"""
        return await io(project_upsert, slug, description, title, category, division, goals)

    @mcp.tool()
    async def team_upsert_tool(scope: str, name: str, body: str,
                               ctx: Context | None = None) -> dict:
        """建/改 team 声明。scope=resource|role;body=条目 YAML 体(不含 name)。过 validate_roster 否则回滚。"""
        return await io(team_upsert, scope, name, body)

    @mcp.tool()
    async def goal_upsert_tool(slug: str, why: str, title: str | None = None,
                               horizon: str | None = None, success: list[str] | None = None,
                               ctx: Context | None = None) -> dict:
        """建/改目标声明(goal/core/goals.yaml)。**budget 与 status 不可由此设** ——
        它们是 project-learner 被考核的分母,指标不能被被测者修改(Goodhart,ADR 0073)。
        新建一律 budget=0 / status=paused,激活须创始人在私域手改。"""
        return await io(goal_upsert, slug, why, title, horizon, success)

    # 工具名对外是 project_upsert / team_upsert / goal_upsert(去掉 _tool 后缀由 FastMCP 按
    # 函数名取,这里显式改名以对齐 persona.DECLARE 的声明)。
    project_upsert_tool.__name__ = "project_upsert"
    team_upsert_tool.__name__ = "team_upsert"
    goal_upsert_tool.__name__ = "goal_upsert"


def selftest():
    """离线自检:三个纯函数可调、走的是 dumper 的同一份 applier、非法输入被既有闸挡。"""
    import tempfile
    ok = []

    def chk(d, c, got=None):
        print(("  ✓ " if c else "  ✗ ") + d + ("" if c else f"  | got: {got!r}"))
        ok.append(bool(c))

    A, I = _appliers()
    chk("复用 dumper 的 applier(不是第二份实现)",
        A._apply_project.__module__ == "apply" and A._apply_team.__module__ == "apply"
        and A._apply_goal.__module__ == "apply")

    core = os.path.join(_REPO, "project", "core")
    slug = "selftest-declare-api"
    path = os.path.join(core, f"{slug}.yaml")
    hh = tempfile.mkdtemp(prefix="oc-declare-")
    saved = {k: os.environ.get(k) for k in ("HERMES_HOME", "OC_PROJECTS_ROOT")}
    for k in saved:
        os.environ.pop(k, None)
    os.environ["HERMES_HOME"] = hh
    try:
        r = project_upsert(slug, "自检:经 MCP 工具建的项目", title="Declare API", category="lab",
                           goals=["venture"])
        chk("project_upsert 落到声明层", r.get("created") and os.path.isfile(path), r)
        import yaml as _y
        doc = _y.safe_load(open(path, encoding="utf-8"))
        chk("exposure 一律 private(工具设不了)", doc.get("exposure") == "private", doc)

        # ADR 0073 不变式 9:无主项目在**入口**就被挡,不留到 CI 才红
        try:
            project_upsert(slug + "-orphan", "自检:没挂目标的项目", category="lab")
            chk("新建项目缺 goals 应拒(无主项目 = 注意力黑洞)", False)
        except I.Rejected:
            chk("新建项目缺 goals 应拒(无主项目 = 注意力黑洞)", True)

        try:
            project_upsert(slug + "-badgoal", "自检", category="lab", goals=["no-such-goal"])
            chk("goals 不在 active 闭集应拒", False)
        except I.Rejected:
            chk("goals 不在 active 闭集应拒", True)

        try:
            project_upsert(slug + "-bad", "x", category="NOT-A-CATEGORY", goals=["venture"])
            chk("非法 category 被既有闸挡", False)
        except I.Rejected:
            chk("非法 category 被既有闸挡", True)

        try:
            team_upsert("resource", "selftest-declare-skill", "description: 缺 labels 的条目\n")
            chk("team 改动过不了 validate_roster 时应拒", False)
        except I.Rejected:
            chk("team 改动过不了 validate_roster 时应拒", True)

        # ── ADR 0073:goal_upsert 的签名即闸 ────────────────────────────────────
        # 这一条守的是**接口形状**,不是行为:budget/status 若哪天被加进签名,
        # Goodhart 防线当场破掉(agent 就能改自己被考核的分母)。签名检查最便宜也最硬。
        import inspect
        params = set(inspect.signature(goal_upsert).parameters)
        chk("goal_upsert 签名里没有 budget/status(Goodhart 防线)",
            not (params & {"budget", "status"}), sorted(params))

        goals_path = os.path.join(_REPO, "goal", "core", "goals.yaml")
        if os.path.isfile(goals_path):
            gbefore = open(goals_path, encoding="utf-8").read()
            try:
                g = goal_upsert("selftest-declare-goal",
                                "自检:经 MCP 工具建的目标,理由至少十个字。", title="自检目标")
                chk("goal_upsert 落到声明层", g.get("created") and g.get("ok"), g)
                chk("新建目标是空壳(budget=0 / status=paused)",
                    g.get("budget") == 0 and g.get("status") == "paused", g)
            finally:
                with open(goals_path, "w", encoding="utf-8") as f:
                    f.write(gbefore)                    # 自检不留痕
        else:
            chk("goal 层未落地,跳过 goal_upsert 落地检查(不算失败)", True)
    finally:
        for p in (path, os.path.join(core, f"{slug}-bad.yaml")):
            if os.path.isfile(p):
                os.remove(p)
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        import subprocess
        subprocess.run([sys.executable, os.path.join(_REPO, "project", "materialize",
                                                     "compile", "views", "gen-projects-view.py")],
                       capture_output=True, text=True, timeout=60)

    print(f"\ndeclare_api selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


if __name__ == "__main__":
    sys.exit(0 if selftest() else 1)
