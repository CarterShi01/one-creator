"""brain-mcp · Cockpit L2 会话 API —— founder-only 的会话索引面。

权威设计:`docs/design/action-plane.md` §3 / §5.4 / §7.3。形制照抄同目录的 `records_api.py`。

## 三条边界(都落成了代码,不是注释)

1. **owner 隔离** —— owner 从**请求身份**取,取别人的会话与不存在返回**同一个** `not_found`,
   不泄漏存在性。用户之间不共池、不可见对方列表(§7.3 ②)。
2. **不存答案正文** —— 只有索引 + 每轮的问题原文。答案在后台 Hermes 的 run 里、有 TTL;
   过期就诚实标注,不从别处伪造(§5.4)。
3. **cockpit-only** —— 这套工具不进手面。会话是**人**在管的东西。

## 🔴 2026-08-04(实施计划 W2):`owner` 参数**已删除**

原先五个工具的签名都是 `async def session_xxx(owner: str, ...)`,`owner` 由调用方传入,
私域**从不校验调用方是否真是这个 owner**。今天安全只因为两件事同时成立:
`is_orchestrator()` 闸 + 全系统只有一个 founder。

第二个用户一上线,这就是一个完整的漏洞:**传一个别人的 owner 字符串就能读/删他的会话。**

修法是**把参数删掉**,不是加一道校验:
  · 加校验 = 参数还在,签名还在诱导调用方传值,下一个人加工具时会照着抄;
  · 删掉   = 这个面上**根本不存在**"指定别人"这个动作,结构性不可表达。
`tests/selftest_sessions.py` 有一条**静态**断言守着(本文件里不许再出现 `owner` 参数)。
"""
from __future__ import annotations

import persona as PERSONA
import principal_ctx as PC
import session_tools as S
from mcp.server.fastmcp import Context


def _owner():
    """本次调用的 owner = 请求身份。

    没有身份时**抛** `PrincipalMissing`(由 `principal_ctx.current()` 抛),不兜底成任何人 ——
    "认不出你是谁就当创始人"在多用户下是灾难。私域本地 stdio 调用要用这套工具的话,
    得显式带上身份,而不是靠一个隐式默认。
    """
    return PC.current()


def register(mcp, *, io, persona=None, tools=None):
    allowed = set(tools or PERSONA.SESSIONS)

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    def _no_identity(tool_name):
        return {"ok": False, "error": "no_principal",
                "detail": "这次调用没有可解析的身份;会话面按 owner 隔离,拒绝按默认身份继续",
                "tool": tool_name}

    @expose("session_create")
    async def session_create(runtime: str = "panel", anchor: dict | None = None,
                             ctx: Context | None = None) -> dict:
        """Open one cockpit L2 session. `anchor` pins it to a project/workitem/goal/area/idea
        so the list groups by object instead of a flat timeline.

        The session belongs to **the caller** — there is no `owner` parameter, by design."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("session_create")
        try:
            owner = _owner()
        except PC.PrincipalMissing:
            return _no_identity("session_create")
        return await io(S.create, owner, runtime, anchor)

    @expose("session_list")
    async def session_list(ctx: Context | None = None) -> dict:
        """List **your own** sessions grouped by anchor; unanchored ones land in the last
        group, newest first. Bodies are not returned — only the index."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("session_list")
        try:
            owner = _owner()
        except PC.PrincipalMissing:
            return _no_identity("session_list")
        return await io(S.grouped, owner)

    @expose("session_get")
    async def session_get(session_id: str, ctx: Context | None = None) -> dict:
        """One of **your** sessions with its turns (question text + run pointer). Answer bodies
        live in the backend run and are not mirrored here. Not-yours and not-found are the
        same error — no existence oracle."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("session_get")
        try:
            owner = _owner()
        except PC.PrincipalMissing:
            return _no_identity("session_get")
        return await io(S.get, owner, session_id)

    @expose("session_append_turn")
    async def session_append_turn(session_id: str, question: str, run_id: str,
                                  flow_id: str | None = None, ctx: Context | None = None) -> dict:
        """Record one turn on **your** session: the question as typed plus the run pointer.
        Never the answer."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("session_append_turn")
        try:
            owner = _owner()
        except PC.PrincipalMissing:
            return _no_identity("session_append_turn")
        return await io(S.append_turn, owner, session_id, question, run_id, flow_id)

    @expose("session_delete")
    async def session_delete(session_id: str, ctx: Context | None = None) -> dict:
        """Drop one of **your** sessions and its index entry. Someone else's is a no-op
        not_found."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("session_delete")
        try:
            owner = _owner()
        except PC.PrincipalMissing:
            return _no_identity("session_delete")
        return await io(S.remove, owner, session_id)
