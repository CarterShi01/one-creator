"""brain-mcp · dispatch — 模式 B「控制中心」的 team 写 / 编排面(intent/control;原 team_api.register_write)。

两件工具,**面已经不同**(ADR 0089 拆开):
  · 落卡(team_commit)  —— **任何手可发起**(`PLAN_INTENTS` ⊂ `HAND_SURFACE`)。判据是
    「规划发生在领卡之前/之外,不在执行路径上」,与 ADR 0084 同源、作用于编排面。
    ADR 0009 单写者不破:brain-mcp 仍是唯一写者,变的是**谁能请求**。
  · 议事(team_discuss)—— 仍 **cockpit-only**:召集全队注意力是控制动作,无判据支持放开。

打工手失明不破(ADR 0011):失明的第一半(看不见整板)由 `recall_api` 的运行时判定独立守住,
不依赖本面的成员关系。team 只读咨询面(资源中心)已拆到 intent/serve/team_read.py(ADR 0041)。
薄包装 L3 适配层(plan_tools / kanban_tools),**不碰 hermes_cli**。
"""
import json as _json

import kanban_tools as K
import persona as PERSONA
import plan_tools as PLAN
import project as P
from mcp.server.fastmcp import Context


def register(mcp, *, io, persona=None, tools=None):
    """按面注册:`team_commit` 手面也有(ADR 0089),`team_discuss` 仍 cockpit-only。

    `tools=` 是**必须**的 —— 两件工具面已经不同,再像从前那样整组同进同出,
    就会把议事一起带进手面(ADR 0089 明确不放开的那一件)。
    """
    allowed = set(tools if tools is not None else (PERSONA.PLAN_INTENTS | PERSONA.TEAM_INTENTS))

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    @expose("team_commit")
    async def team_commit(subtasks: list[dict], goal: str | None = None,
                          root_assignee: str | None = None,
                          planner_ref: str | None = None,
                          project: str | None = None, board: str | None = None,
                          ctx: Context | None = None) -> dict:
        """把**拆好定稿**的计划落成看板卡(大脑作为 board 控制结构的单写者;ADR 0008/0009)。
        subtasks=[{title, body?, assignee?, depends_on?(0-based 下标)}];assignee 自动校验/改写到真 profile(对齐①)。
        `planner_ref` 声明**你是哪个规划者**(形如 `agent://cc-opus`),会写进这件活的 `planner_ref` 溯源字段。
        落卡后 dispatcher 促 ready 卡 → hand!=none 路由到人驱动 bridge(执行时人在 CC + CC permission 是闸)。
        **任何手都可以调**(ADR 0089:规划发生在领卡之前/之外,不在执行路径上)。"""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return {"project": sc["board"], "via": sc["via"],
                **(await io(PLAN.stage_plan, subtasks, goal=goal, board=sc["board"],
                            root_assignee=root_assignee, planner_ref=planner_ref))}

    @expose("team_discuss")
    async def team_discuss(question: str, panel: list[str] | None = None,
                           chair: str = "team-discuss", rounds: int = 4,
                           mode: str = "state_machine",
                           project: str | None = None, board: str | None = None,
                           ctx: Context | None = None) -> dict:
        """召集多个 profile 就一个议题**异步讨论**(议事面,ADR 0032)。建一张议事卡(skills=[discuss]),
        dispatcher 经 handoff 路由到议事 driver(oc-discuss):chair 主持 + panel 里的**真 profile** 经
        `hermes -p <role> chat` 轮流发言 → 收敛出【共识 / 分歧 / 建议】纪要,写回卡 result + 回流项目记忆 + 飞书通知。

        异步:本调用建卡即返回 id,纪要稍后落 result。panel 默认 architect+security,chair 默认 team-discuss。
        **只 founder 座舱(orchestrator)可调** —— 召集全队议事是控制动作(建卡);议事只产纪要、不派活、不写 board 结构。"""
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
