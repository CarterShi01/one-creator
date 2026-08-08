"""brain-mcp · declare_api — 声明层写工具(ADR 0072 补 0071 在隧道路径上的缺口)。

**为什么需要它**:ADR 0071 裁定功能对等、让公网能建 project / 改 team 声明,但那条链路是
「公网 → bus 意图 → usecases/appliers.py」。ADR 0072 把主路换成隧道直调 brain-mcp 之后,
这两个能力**在 MCP 工具面上并不存在** —— brain-mcp 有 memory_write / squad_set / team_commit,
唯独没有"建项目"和"改 team 声明"。不补,0071 的对等在新主路上就落空了。

**不重写实现**:两个工具直接调 `usecases/appliers.py` 的 `_apply_project` / `_apply_team` ——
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
_BRAIN = os.path.dirname(_HERE)
_REPO = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402
import mutation_contract as MUTATION  # noqa: E402


def _appliers():
    """惰性接 applier 与入境校验。返回 (appliers 模块, ingress 模块)。

    ★ 2026-07-28:两者已从 `dumper/` 搬进 brain-mcp
    (`apply.py` → `usecases/appliers.py`、`intents.py` → `kernel/boundary/ingress.py`),
    原先那段 `sys.path.insert(_REPO/"dumper")` 的手工 hack 随之消失 ——
    `_paths.py` 的扁平导入直接解析得到。惰性导入保留:selftest 环境可能没装齐依赖。
    """
    import declare
    return declare._appliers()


def project_upsert(slug, description, title=None, category=None, division=None,
                   area=None, goals=None, members=None, intent_id=None,
                   approval_ref=None, approval_choice=None, approval_source=None):
    """建/改一个项目声明 → `project/core/<slug>.yaml`(ADR 0069 声明层,在 git 里)。

    幂等 upsert。**exposure 不可由本工具设** —— 它是数据 scope 的单向门,只能创始人在私域改
    (ADR 0071 §4);已存在项目的 exposure 原样保留。

    `area` = 归属领域(**单值,新建必填**,ADR 0076)—— 每个项目必须归属一个 active 领域,
    无主项目 = 注意力黑洞(不变式 9)。改已有项目时不给则保留原值。
    `goals` = 服务哪些目标(**多对多、可选、可跨领域**)—— 维护型项目只挂 area 不挂 goals。

    `members` = **谁能看这个项目**(可见性,不是所有权)。storage-convergence M4 起它是
    中心 Memory 空间可见性的**唯一声明源**;此前它有 schema、有消费者,却没有写路径
    (本函数连参数都没有)—— 声明了却写不进去 = 死字段。
    **不给 = 保留原值;显式给空数组 = 分区给零个人**(与「没声明」不是一回事)。
    """
    import declare
    with MUTATION.optional_approval_context(approval_ref, approval_choice, approval_source):
        return MUTATION.execute(
            "project_upsert", declare.project_upsert, slug, description, title,
            category, division, area, goals, members, intent_id)


def team_upsert(scope, name, body, intent_id=None,
                approval_ref=None, approval_choice=None, approval_source=None):
    """建/改一条 team/capability 声明。

    `scope=role` 写 `team/core/roster.yaml`;`scope=resource` 是兼容 façade,
    写 `capability/core/catalog.yaml`。在 Capability 拥有独立 domain contract 之前,
    不新增裸 `capability_upsert` 工具,避免出现"有 mutation、无 domain"的第二套事实源。

    `body` = 该条目的 YAML 映射体(**不含 name**,name 从参数来)。
    写入后跑 `validate_roster.py`,**红则整文件回滚并报错** —— 安全不靠"不让写",
    靠既有的 as-code 闸(ADR 0071 §五二)。
    """
    import declare
    with MUTATION.optional_approval_context(approval_ref, approval_choice, approval_source):
        return MUTATION.execute("team_upsert", declare.team_upsert, scope, name, body,
                                intent_id)


def goal_upsert(slug, why, area=None, title=None, horizon=None, success=None, intent_id=None,
                approval_ref=None, approval_choice=None, approval_source=None):
    """建/改一个**目标**声明 → `goal/core/goals.yaml`(ADR 0073 建,0076 拆两海拔)。

    幂等 upsert。**`status` 不可由本工具设;`budget` 已不是目标的字段**(搬到了领域)。
    目标的完成/放弃是创始人的判断,不该由 agent 翻。

    `area` = 归属领域(**单值,新建必填**)—— 没归属的目标算不进任何领域的份额,等于隐形。
    新建条目 status 落 `active`(0076 后目标不持配额,新建不扰动任何配额计算)。
    """
    import declare
    with MUTATION.optional_approval_context(approval_ref, approval_choice, approval_source):
        return MUTATION.execute("goal_upsert", declare.goal_upsert, slug, why, area,
                                title, horizon, success, intent_id)


def area_upsert(slug, why, title=None, standard=None, objects=None, intent_id=None,
                approval_ref=None, approval_choice=None, approval_source=None):
    """建/改一个**领域**声明 → `goal/core/areas.yaml`(ADR 0076,注意力配额的真相源)。

    幂等 upsert。**`budget` 与 `status` 不可由本工具设 —— 签名里根本没有这两个参数。**
    理由(Goodhart):`project-learner` 被考核的核心产出是「错配度 = |实际份额 − budget|」,
    如果 agent 能改 budget,就能通过调配额让错配自动消失,整个诊断退化成噪声。
    **指标不能被被测者修改。** 与 `project_upsert` 不许设 `exposure`(单向门)同一条纪律:
    **它们都是控制器,不是数据**,只能创始人在私域手改。

    `standard` = 维持标准(什么算健康)—— 领域永不结束,故它没有 success 只有 standard。
    `objects` = 该域的一等对象(内容名词,如 Opportunity/Bet/Experiment)。

    新建条目一律落 `budget: 0` / `status: paused`(空壳:不占配额、接不了项目),
    要激活得创始人手改 —— 漏配的后果保守而非污染指标。
    """
    import declare
    with MUTATION.optional_approval_context(approval_ref, approval_choice, approval_source):
        return MUTATION.execute("area_upsert", declare.area_upsert, slug, why, title,
                                standard, objects, intent_id)


def register(mcp, *, io, persona=None):
    async def project_upsert_tool(slug: str, description: str, title: str | None = None,
                                  category: str | None = None, division: str | None = None,
                                  area: str | None = None, goals: list[str] | None = None,
                                  members: list[str] | None = None,
                                  approval_ref: str | None = None,
                                  approval_choice: str | None = None,
                                  approval_source: str | None = None,
                                  ctx: Context | None = None) -> dict:
        """建/改项目声明(project/core/<slug>.yaml)。exposure 不可由此设(单向门,私域改)。
        area = 归属领域(单值,**新建必填**),无主项目 = 注意力黑洞(ADR 0076);
        goals = 服务哪些目标(多对多可选,可跨领域);
        members = 谁能看这个项目(可见性,中心 Memory 空间据此判读写;不给=保留原值)。"""
        return await io(project_upsert, slug, description, title, category, division,
                        area, goals, members, None, approval_ref, approval_choice,
                        approval_source)

    async def team_upsert_tool(scope: str, name: str, body: str,
                               approval_ref: str | None = None,
                               approval_choice: str | None = None,
                               approval_source: str | None = None,
                               ctx: Context | None = None) -> dict:
        """建/改 team/capability 声明。scope=role 写 roster;scope=resource 写 capability catalog。"""
        return await io(team_upsert, scope, name, body, None, approval_ref,
                        approval_choice, approval_source)

    async def goal_upsert_tool(slug: str, why: str, area: str | None = None,
                               title: str | None = None,
                               horizon: str | None = None, success: list[str] | None = None,
                               approval_ref: str | None = None,
                               approval_choice: str | None = None,
                               approval_source: str | None = None,
                               ctx: Context | None = None) -> dict:
        """建/改**目标**声明(goal/core/goals.yaml —— 有终点的那一层)。
        **status 不可由此设**(完成/放弃是创始人的判断);budget 已搬至领域。
        area = 归属领域(单值,新建必填,ADR 0076)。"""
        return await io(goal_upsert, slug, why, area, title, horizon, success, None,
                        approval_ref, approval_choice, approval_source)

    async def area_upsert_tool(slug: str, why: str, title: str | None = None,
                               standard: str | None = None,
                               objects: list[str] | None = None,
                               approval_ref: str | None = None,
                               approval_choice: str | None = None,
                               approval_source: str | None = None,
                               ctx: Context | None = None) -> dict:
        """建/改**领域**声明(goal/core/areas.yaml —— 永不结束、持配额的那一层)。
        **budget 与 status 不可由此设** —— 它们是 project-learner 被考核的分母,
        指标不能被被测者修改(Goodhart,ADR 0073 裁决 D / 0076)。
        新建一律 budget=0 / status=paused,激活须创始人在私域手改。"""
        return await io(area_upsert, slug, why, title, standard, objects, None,
                        approval_ref, approval_choice, approval_source)

    # FastMCP 在 decoration 时读取函数名；必须先改名再注册。
    project_upsert_tool.__name__ = "project_upsert"
    team_upsert_tool.__name__ = "team_upsert"
    goal_upsert_tool.__name__ = "goal_upsert"
    area_upsert_tool.__name__ = "area_upsert"
    for tool in (project_upsert_tool, team_upsert_tool, goal_upsert_tool, area_upsert_tool):
        mcp.tool()(tool)


def selftest():
    """离线自检:三个纯函数可调、走的是同一份 applier、非法输入被既有闸挡。"""
    import tempfile
    ok = []

    def chk(d, c, got=None):
        print(("  ✓ " if c else "  ✗ ") + d + ("" if c else f"  | got: {got!r}"))
        ok.append(bool(c))

    A, I = _appliers()
    # 盯住"不是第二份实现":三个 applier 必须都来自同一个 appliers 模块。
    # 2026-07-28:模块名从 `apply` 改为 `appliers`(dumper/ 并入 brain-mcp)——
    # 这条断言写死了模块名,搬迁时它**如实报红**了,是好事。
    _mods = {A._apply_project.__module__, A._apply_team.__module__, A._apply_goal.__module__}
    chk("复用同一份 applier(不是第二份实现)", _mods == {"appliers"}, _mods)

    core = os.path.join(_REPO, "project", "core")
    slug = "selftest-declare-api"
    path = os.path.join(core, f"{slug}.yaml")
    hh = tempfile.mkdtemp(prefix="oc-declare-")
    saved = {k: os.environ.get(k) for k in ("HERMES_HOME", "OC_PROJECTS_ROOT",
                                            "OC_MUTATION_AUDIT_LOG")}
    for k in saved:
        os.environ.pop(k, None)
    os.environ["HERMES_HOME"] = hh
    os.environ["OC_MUTATION_AUDIT_LOG"] = os.path.join(hh, "audit", "mutations.jsonl")
    try:
        r = project_upsert(slug, "自检:经 MCP 工具建的项目", title="Declare API", category="lab",
                           area="amplifier",
                           approval_ref="records://approval:command:project:selftest-declare-api",
                           approval_choice="once", approval_source="command:/project")
        chk("project_upsert 落到声明层", r.get("created") and os.path.isfile(path), r)
        import yaml as _y
        doc = _y.safe_load(open(path, encoding="utf-8"))
        chk("exposure 一律 private(工具设不了)", doc.get("exposure") == "private", doc)
        audit_rows = MUTATION.read()
        chk("project_upsert 可携带 durable approval ref",
            any(row.get("mutation") == "project_upsert"
                and row.get("approval_ref") == "records://approval:command:project:selftest-declare-api"
                and row.get("approval_source") == "command:/project"
                for row in audit_rows), audit_rows)

        # ADR 0076 不变式 9:无主项目在**入口**就被挡,不留到 CI 才红
        try:
            project_upsert(slug + "-orphan", "自检:没归属领域的项目", category="lab")
            chk("新建项目缺 area 应拒(无主项目 = 注意力黑洞)", False)
        except I.Rejected:
            chk("新建项目缺 area 应拒(无主项目 = 注意力黑洞)", True)

        try:
            project_upsert(slug + "-badarea", "自检", category="lab", area="no-such-area")
            chk("area 不在 active 闭集应拒", False)
        except I.Rejected:
            chk("area 不在 active 闭集应拒", True)

        try:
            project_upsert(slug + "-badgoal", "自检", category="lab", area="amplifier",
                           goals=["no-such-goal"])
            chk("goals 不在 active 闭集应拒", False)
        except I.Rejected:
            chk("goals 不在 active 闭集应拒", True)

        try:
            project_upsert(slug + "-bad", "x", category="NOT-A-CATEGORY", area="amplifier")
            chk("非法 category 被既有闸挡", False)
        except I.Rejected:
            chk("非法 category 被既有闸挡", True)

        try:
            team_upsert("resource", "selftest-declare-skill", "description: 缺 labels 的条目\n")
            chk("team 改动过不了 validate_roster 时应拒", False)
        except I.Rejected:
            chk("team 改动过不了 validate_roster 时应拒", True)

        # ── ADR 0073/0076:签名即闸 ────────────────────────────────────────────
        # 这两条守的是**接口形状**,不是行为:budget/status 若哪天被加进签名,
        # Goodhart 防线当场破掉(agent 就能改自己被考核的分母)。签名检查最便宜也最硬。
        # 0076 后配额住领域,故 area_upsert 那一条才是真正的 Goodhart 防线。
        import inspect
        params = set(inspect.signature(goal_upsert).parameters)
        chk("goal_upsert 签名里没有 budget/status",
            not (params & {"budget", "status"}), sorted(params))
        aparams = set(inspect.signature(area_upsert).parameters)
        chk("area_upsert 签名里没有 budget/status(Goodhart 防线)",
            not (aparams & {"budget", "status"}), sorted(aparams))

        goals_path = os.path.join(_REPO, "goal", "core", "goals.yaml")
        if os.path.isfile(goals_path):
            gbefore = open(goals_path, encoding="utf-8").read()
            try:
                g = goal_upsert("selftest-declare-goal",
                                "自检:经 MCP 工具建的目标,理由至少十个字。",
                                area="amplifier", title="自检目标")
                chk("goal_upsert 落到声明层", g.get("created") and g.get("ok"), g)
                chk("新建目标归属落地(0076:归属唯一)", g.get("area") == "amplifier", g)
            finally:
                with open(goals_path, "w", encoding="utf-8") as f:
                    f.write(gbefore)                    # 自检不留痕
        else:
            chk("goal 层未落地,跳过 goal_upsert 落地检查(不算失败)", True)

        areas_path = os.path.join(_REPO, "goal", "core", "areas.yaml")
        if os.path.isfile(areas_path):
            abefore = open(areas_path, encoding="utf-8").read()
            try:
                a = area_upsert("selftest-declare-area",
                                "自检:经 MCP 工具建的领域,理由至少十个字。", title="自检领域")
                chk("area_upsert 落到声明层", a.get("created") and a.get("ok"), a)
                chk("新建领域是空壳(budget=0 / status=paused)",
                    a.get("budget") == 0 and a.get("status") == "paused", a)
            finally:
                with open(areas_path, "w", encoding="utf-8") as f:
                    f.write(abefore)                    # 自检不留痕
        else:
            chk("领域层未落地,跳过 area_upsert 落地检查(不算失败)", True)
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
