"""brain-mcp · Cockpit L2 会话 API —— founder-only 的会话索引面。

权威设计:`docs/design/action-plane.md` §3 / §5.4 / §7.3。形制照抄同目录的 `records_api.py`。

## 三条边界(都落成了代码,不是注释)

1. **owner 隔离** —— 每次调用必须带 `owner`,取别人的会话与不存在返回**同一个** `not_found`,
   不泄漏存在性。partner 之间不共池、不可见对方列表(§7.3 ②)。
2. **不存答案正文** —— 只有索引 + 每轮的问题原文。答案在 panel 的 BotRun 里、有 TTL;
   过期就诚实标注,不从别处伪造(§5.4)。
3. **cockpit-only** —— 这套工具不进 bot 的 manifest。会话是**人**在管的东西,
   让 LLM 能删你的历史没有任何好处,只多一个攻击面(权限只在 L0,而这不是 L0 能力)。
"""
from __future__ import annotations

import persona as PERSONA
import session_tools as S
from mcp.server.fastmcp import Context


def register(mcp, *, io, persona=None, tools=None):
    allowed = set(tools or PERSONA.SESSIONS)

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    @expose("session_create")
    async def session_create(owner: str, runtime: str = "panel", anchor: dict | None = None,
                             ctx: Context | None = None) -> dict:
        """Open one cockpit L2 session. `anchor` pins it to a project/workitem/goal/area/idea
        so the list groups by object instead of a flat timeline. Founder cockpit only."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("session_create")
        return await io(S.create, owner, runtime, anchor)

    @expose("session_list")
    async def session_list(owner: str, ctx: Context | None = None) -> dict:
        """List this owner's sessions grouped by anchor; unanchored ones land in the last
        group, newest first. Bodies are not returned — only the index."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("session_list")
        return await io(S.grouped, owner)

    @expose("session_get")
    async def session_get(owner: str, session_id: str, ctx: Context | None = None) -> dict:
        """One session with its turns (question text + run pointer). Answer bodies live in the
        panel run store and are not mirrored here. Not-yours and not-found are the same error."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("session_get")
        return await io(S.get, owner, session_id)

    @expose("session_append_turn")
    async def session_append_turn(owner: str, session_id: str, question: str, run_id: str,
                                  flow_id: str | None = None, ctx: Context | None = None) -> dict:
        """Record one turn: the question as typed plus the run pointer. Never the answer."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("session_append_turn")
        return await io(S.append_turn, owner, session_id, question, run_id, flow_id)

    @expose("session_delete")
    async def session_delete(owner: str, session_id: str, ctx: Context | None = None) -> dict:
        """Drop one session and its index entry. Deleting someone else's is a no-op not_found."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("session_delete")
        return await io(S.remove, owner, session_id)
