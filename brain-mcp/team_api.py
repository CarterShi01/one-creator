"""brain-mcp · team_api — ORCHESTRATE 纵切(L2 意图层,docs/design/interaction-alignment.md §9)。

规划面:路由契约(team_surface)/ 落卡(team_commit)/ 查团队(team_roster)。**cockpit-only**——
打工手不规划,只 founder 座舱(orchestrator)注册本片(server.py 条件注册 + 此处 call-time 兜底)。
薄包装 L3 适配层(team_tools / routing / plan_tools),**不碰 hermes_cli**(routing 内部才 import 原生)。
"""
import json as _json

import kanban_tools as K
import persona as PERSONA
import plan_tools as PLAN
import project as P
import routing as ROUTING
import team_tools as TEAM
from mcp.server.fastmcp import Context


def register(mcp, *, io, persona=None):
    @mcp.tool()
    def team_surface(project: str | None = None, scope: str | None = None) -> dict:
        """路由契约只读面(Zone-0,**不跑 LLM**):返回**本项目 roster(角色名+描述)**,供 CC `/team` 用自己的
        Opus 读描述对任务做 dry-run 路由 —— 和 Hermes 落卡**同源**(同一份角色描述;改描述 → 路由随之变)。
        ADR 0033 步①:不再返回原生 `kanban_decompose` 私有 prompt(去脆耦合);路由面 = 描述本身(ADR 0016)。
        `project` 给则按项目作用域过滤;不给=全 roster。
        `scope` 给则**按组织树子树再收窄**(roster v2 selector,如 `division ~ engineering`)——
        一只做开发任务的手只在开发部门里路由,扁平存储仍可扩展到 100+ profile(纯 OC 侧,不碰原生)。
        **裸客户端可直接调,不需 roots。** 这是路由的正主;team_roster 的关键词匹配仅离线兜底。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("team_surface")
        if scope and hasattr(TEAM, "scoped_roster"):
            roster = TEAM.scoped_roster(project, scope)
        elif hasattr(TEAM, "project_roster"):
            roster = TEAM.project_roster(project)
        else:
            roster = TEAM._load_roster()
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

    @mcp.tool()
    def team_resources(project: str | None = None, hand: str = "cc") -> dict:
        """本项目可装的**资源候选**(skill/mcp/plugin,带描述),供 `/team` 咨询面挑装备 —— 经 brain 返回,
        **任何项目手都能查**(不依赖本地 `team/`;和 team_surface 一样走脑,这才让"装备咨询"在项目手里成立)。
        候选 = `resources.yaml` 按 labels.project/hand scope 过滤(单一真相源,ADR 0036);手侧 Opus 据描述挑
        最小子集(只读,不 enable;真开走 `/team enable`)。cli/toolset 不收(ADR 0038)。**cockpit-only**。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("team_resources")
        return TEAM.project_resource_candidates(project, hand)

    @mcp.tool()
    async def team_discuss(question: str, panel: list[str] | None = None,
                           chair: str = "team-discuss", rounds: int = 4,
                           mode: str = "state_machine",
                           project: str | None = None, board: str | None = None,
                           ctx: Context | None = None) -> dict:
        """召集多个 profile 就一个议题**异步讨论**(议事面,ADR 0032)。建一张议事卡(skills=[discuss]),
        dispatcher 经 handoff 路由到议事 driver(oc-discuss):chair 主持 + panel 里的**真 profile** 经
        `hermes -p <role> chat` 轮流发言(借 AutoGen speaker-selection + termination)→ 收敛出
        【共识 / 分歧 / 建议】纪要,写回卡 result(webui 可看)+ 回流项目记忆 + 飞书通知。

        异步:本调用建卡即返回 id,纪要稍后落 result(议事 ~分钟级,别同步等)。panel 默认 architect+security
        (设计 vs 风险),chair 默认 team-discuss(议事面对齐 profile)。**只 founder 座舱(orchestrator)可调** —— 召集全队
        议事是规划动作;且议事**只产纪要、不派活、不写 board 结构**(单写者不破,ADR 0008/0009)。"""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("team_discuss")
        if not (question or "").strip():
            return {"error": "empty question"}
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        spec = {"question": question.strip(), "panel": panel or ["architect", "security"],
                "chair": chair, "rounds": rounds, "mode": mode}
        r = await io(K.create, "讨论:" + question.strip()[:40], assignee=chair,
                     body=_json.dumps(spec, ensure_ascii=False), board=sc["board"],
                     skills=[K.DISCUSS_SKILL])
        return {"project": sc["board"], "via": sc["via"], "discussion": "started (async)",
                "panel": spec["panel"], "chair": chair,
                "note": "议事 driver 异步跑;纪要将落卡 result + 飞书通知(数分钟)。", **r}
