"""brain-mcp · team_api — ORCHESTRATE 纵切(L2 意图层,docs/design/interaction-alignment.md §9)。

规划面:路由契约(team_surface)/ 落卡(team_commit)/ 查团队(team_roster)。**cockpit-only**——
打工手不规划,只 founder 座舱(orchestrator)注册本片(server.py 条件注册 + 此处 call-time 兜底)。
薄包装 L3 适配层(team_tools / routing / plan_tools),**不碰 hermes_cli**(routing 内部才 import 原生)。
"""
import persona as PERSONA
import plan_tools as PLAN
import project as P
import routing as ROUTING
import team_tools as TEAM
from mcp.server.fastmcp import Context


def register(mcp, *, io, persona=None):
    @mcp.tool()
    def team_surface(project: str | None = None) -> dict:
        """路由契约只读面(Zone-0,**不跑 LLM**):返回**本项目 roster(角色名+描述)**,供 CC `/team` 用自己的
        Opus 读描述对任务做 dry-run 路由 —— 和 Hermes 落卡**同源**(同一份角色描述;改描述 → 路由随之变)。
        ADR 0033 步①:不再返回原生 `kanban_decompose` 私有 prompt(去脆耦合);路由面 = 描述本身(ADR 0016)。
        `project` 给则按项目作用域过滤;不给=全 roster。**裸客户端可直接调,不需 roots。**
        这是路由的正主;team_roster 的关键词匹配仅离线兜底。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("team_surface")
        roster = TEAM.project_roster(project) if hasattr(TEAM, "project_roster") else TEAM._load_roster()
        return ROUTING.routing_surface(roster)

    @mcp.tool()
    async def team_commit(subtasks: list[dict], goal: str | None = None,
                          root_assignee: str | None = None,
                          project: str | None = None, board: str | None = None,
                          ctx: Context | None = None) -> dict:
        """把**你+Opus 在 CC 里拆好定稿**的计划落成看板卡(大脑作为 board 控制结构的单写者;ADR 0008/0009)。
        subtasks=[{title, body?, assignee?, depends_on?(0-based 下标)}];assignee 自动校验/改写到真 profile(对齐①)。
        落卡后 dispatcher 促 ready 卡 → hand!=none 路由到人驱动 bridge(执行时人在 CC + CC permission 是闸)。
        **只 founder 座舱面(orchestrator)可调** —— 落卡是控制动作,打工手不能 commit(见 team_surface 路由)。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("team_commit")
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return {"project": sc["board"], "via": sc["via"],
                **(await io(PLAN.stage_plan, subtasks, goal=goal, board=sc["board"],
                            root_assignee=root_assignee))}

    @mcp.tool()
    def team_roster(role: str | None = None, capability: str | None = None,
                    division: str | None = None, tier: str | None = None,
                    question: str | None = None, manifest: bool = False) -> dict:
        """查团队(只读,cockpit-only)。三合一:
        - 默认 / role / capability / division / tier → **roster 查询**(23 角色 × 11 部门;role=精确名→全记录;
          否则按 capability(关键词)/ division / tier 过滤;空=全列)。挑活该归谁。
        - `manifest=True` → **整 team 发现面投影**(ADR 0007):roles + executors(座位)+ tools(invoke:tool)。
        - `question='一句意图'` → **(降级=离线兜底)** 关键词/bigram 候选角色 + 能力缺口提示。**不是原生路由**——
          正主是 team_surface(原生 decompose dry-run);只在原生 prompt 不可达或要秒回粗筛时用。只读不落卡。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("team_roster")
        if manifest:
            return TEAM.team_manifest()
        if question:
            return TEAM.consult(question)
        return TEAM.roster_query(role=role, capability=capability, division=division, tier=tier)
