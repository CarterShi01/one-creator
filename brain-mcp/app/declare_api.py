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
    async def team_upsert_tool(scope: str, name: str, body: str,
                               approval_ref: str | None = None,
                               approval_choice: str | None = None,
                               approval_source: str | None = None,
                               ctx: Context | None = None) -> dict:
        """建/改 team/capability 声明。scope=role 写 roster;scope=resource 写 capability catalog。"""
        return await io(team_upsert, scope, name, body, None, approval_ref,
                        approval_choice, approval_source)

    # FastMCP 在 decoration 时读取函数名；必须先改名再注册。
    team_upsert_tool.__name__ = "team_upsert"
    mcp.tool()(team_upsert_tool)

    # ── goal / area:改由 GoalManager 反射注册(ADR 0103 G5)──────────────────
    #
    # 工具名、schema、行为**逐字节不变** —— 对等性证明 #1 在
    # `tests/selftest_goal_reflect.py` 里逐条盯着(参数集 · 无 budget/status ·
    # area 是 active 领域 enum · approval 三元组)。
    #
    # **team 仍走上面的手写注册**:它的公民还没迁(A2 只碰 project)。
    # team 迁完后,这整个 register() 退化成一句 reflect.register_tools。
    import citizen_reflect as reflect
    from goal.manager import GoalManager
    from project.manager import ProjectManager
    reflect.register_tools(mcp, GoalManager, io=io,
                           only={"goal_upsert", "area_upsert", "focus_update"})
    reflect.register_tools(mcp, ProjectManager, io=io, only={"project_upsert"})
    # team 刻意**不在这里反射注册**:两个 typed 写是 exposure="internal"(不上工具面),
    # 手面上唯一的动词是下面那个手写的 `team_upsert` 门面(ADR 0103 B4 裁决 A)。


def selftest():
    """离线自检:team 仍走 applier、三个 bus 适配器只转调公民、反射出的形状对。"""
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
    chk("team 仍复用同一份 applier(不是第二份实现)",
        A._apply_team.__module__ == "appliers", A._apply_team.__module__)

    import inspect as _inspect
    # B4 G6:team 的适配器也转调公民了,一并纳入这道闸。
    #
    # ⚠️ 2026-08-10:判据从「数 `.invoke(` 出现四次」改成「四个适配器都经
    #    `_as_rejected` 转调 `.invoke`」—— 四份内联的异常翻译收成了一个共用函数之后,
    #    调用形状变成 `_as_rejected(<Manager>().invoke, …)`,`.invoke` 后面不再紧跟括号。
    #    **数字面量的断言会随重构漂**,盯的该是性质:不自带落盘 + 四个都转调公民。
    _bus = "".join(_inspect.getsource(fn) for fn in
                   (A._apply_goal_intent, A._apply_area_intent, A._apply_project_intent,
                    A._apply_team, A._team_scopes))    # scope→操作名的表在 _team_scopes 里
    chk("goal/area/project/team 的 bus 适配器只转调公民,不自带落盘实现",
        "_upsert_yaml_entry" not in _bus
        and _bus.count("_as_rejected(") == 4 and _bus.count(".invoke") == 4
        and all(n in _bus for n in ("goal_upsert", "area_upsert", "project_upsert",
                                    "role_upsert", "resource_upsert")))

    # ★ ADR 0103 A2:project 的落地测试随实现搬走了。
    #   旧块直调 `project_upsert(...)` 写真声明层再回滚 —— 那个函数已经不在这里。
    #   落地行为由**对等性证明 #2** 守过(8 份声明文件字节对等),形状由下面的反射断言守。
    #   `team` 的那条落地测试**保留**:它的公民还没迁,那条闸还在这里。
    try:
        team_upsert("resource", "selftest-declare-skill", "description: 缺 labels 的条目\n")
        chk("team 改动过不了 validate_roster 时应拒", False)
    except I.Rejected:
        chk("team 改动过不了 validate_roster 时应拒", True)

    # ── 签名即闸(ADR 0073/0076/0103)──────────────────────────────────────
    # 守的是**接口形状**不是行为:一个不可写字段若哪天被加进签名,那道防线当场破掉。
    # ADR 0103 后这些形状由字段修饰(`founder_only`)结构性保证,断言随之
    # 从「函数签名」搬到「反射出的 schema」。
    reflect_gate = os.path.join(_BRAIN, "tests", "selftest_goal_reflect.py")
    chk("形状闸已移交 selftest_goal_reflect(文件在,不许被顺手删)",
        os.path.isfile(reflect_gate), reflect_gate)

    import citizen_reflect as _reflect
    from goal.manager import GoalManager as _GM
    from project.manager import ProjectManager as _PM
    for _mgr, _name, _forbidden in ((_GM, "goal_upsert", {"budget", "status"}),
                                    (_GM, "area_upsert", {"budget", "status"}),
                                    (_PM, "project_upsert", {"exposure"})):
        _props = set(_reflect.tool_specs(_mgr, only={_name})[0]["inputSchema"]["properties"])
        chk("%s 反射出的 schema 里没有 %s" % (_name, "/".join(sorted(_forbidden))),
            not (_props & _forbidden), sorted(_props))

    print(f"\ndeclare_api selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


if __name__ == "__main__":
    sys.exit(0 if selftest() else 1)
