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
    写 `team/core/catalog.yaml`。在 Capability 拥有独立 domain contract 之前,
    不新增裸 `capability_upsert` 工具,避免出现"有 mutation、无 domain"的第二套事实源。

    `body` = 该条目的 YAML 映射体(**不含 name**,name 从参数来)。
    写入后跑 `validate_roster.py`,**红则整文件回滚并报错** —— 安全不靠"不让写",
    靠既有的 as-code 闸(ADR 0071 §五二)。
    """
    import declare
    with MUTATION.optional_approval_context(approval_ref, approval_choice, approval_source):
        return MUTATION.execute("team_upsert", declare.team_upsert, scope, name, body,
                                intent_id)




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

    # FastMCP 在 decoration 时读取函数名；必须先改名再注册。
    project_upsert_tool.__name__ = "project_upsert"
    team_upsert_tool.__name__ = "team_upsert"
    for tool in (project_upsert_tool, team_upsert_tool):
        mcp.tool()(tool)

    # ── goal / area:改由 GoalManager 反射注册(ADR 0103 G5)──────────────────
    #
    # 工具名、schema、行为**逐字节不变** —— 对等性证明 #1 在
    # `tests/selftest_goal_reflect.py` 里逐条盯着(参数集 · 无 budget/status ·
    # area 是 active 领域 enum · approval 三元组)。
    #
    # project / team **仍走上面的手写注册**:它们的公民还没迁,打样只碰 goal。
    # 那两个公民迁完后,这整个 register() 退化成一句 reflect.register_tools。
    import citizen_reflect as reflect
    from goal.manager import GoalManager
    reflect.register_tools(mcp, GoalManager, io=io,
                           only={"goal_upsert", "area_upsert"})


def selftest():
    """离线自检:三个纯函数可调、走的是同一份 applier、非法输入被既有闸挡。"""
    import tempfile
    ok = []

    def chk(d, c, got=None):
        print(("  ✓ " if c else "  ✗ ") + d + ("" if c else f"  | got: {got!r}"))
        ok.append(bool(c))

    A, I = _appliers()
    # 盯住"不是第二份实现" —— 这条断言的**意图**没变,只是随迁移换了盯的地方。
    #
    # 2026-07-28:模块名从 `apply` 改为 `appliers`,它如实报红了,是好事。
    # ADR 0103 G6:goal/area 的 applier 搬进了 `goal/manager.py`,所以这里
    # ①仍盯 project/team 在同一个 appliers 模块;
    # ②改盯 goal/area 的 bus 适配器**转调公民**而不是自带第二份实现
    #   —— 判据是那两个适配器不许出现 `_upsert_yaml_entry`(落盘动作)。
    _mods = {A._apply_project.__module__, A._apply_team.__module__}
    chk("project/team 复用同一份 applier(不是第二份实现)", _mods == {"appliers"}, _mods)

    import inspect as _inspect
    _bus = _inspect.getsource(A._apply_goal_intent) + _inspect.getsource(A._apply_area_intent)
    chk("goal/area 的 bus 适配器只转调公民,不自带落盘实现",
        "_upsert_yaml_entry" not in _bus and ".invoke(" in _bus
        and "goal_upsert" in _bus and "area_upsert" in _bus)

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

        # ── ADR 0073/0076/0103:签名即闸 ──────────────────────────────────────
        # 守的是**接口形状**不是行为:budget/status 若哪天被加进签名,Goodhart 防线
        # 当场破掉(agent 就能改自己被考核的分母)。签名检查最便宜也最硬。
        #
        # ★ ADR 0103 后 goal/area 的形状由 `founder_only` 结构性保证,断言随之
        #   从「这两个函数的签名」搬到「反射出的 schema」——
        #   `tests/selftest_goal_reflect.py` 断言 ③ 盯着,且它同时盯 4 个更强的性质
        #   (参数集对齐冻结基线 · area 是 active 闭集 enum · approval 三元组 · 无 budget/status)。
        #   这里只留一条**指针断言**:那个 selftest 必须还在,不许被顺手删掉。
        reflect_gate = os.path.join(_BRAIN, "tests", "selftest_goal_reflect.py")
        chk("goal/area 的形状闸已移交 selftest_goal_reflect(文件在)",
            os.path.isfile(reflect_gate), reflect_gate)

        import citizen_reflect as _reflect
        from goal.manager import GoalManager as _GM
        for _name in ("goal_upsert", "area_upsert"):
            _props = set(_reflect.tool_specs(_GM, only={_name})[0]["inputSchema"]["properties"])
            chk("%s 反射出的 schema 里没有 budget/status" % _name,
                not (_props & {"budget", "status"}), sorted(_props))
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
