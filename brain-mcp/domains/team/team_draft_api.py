"""brain-mcp · team_draft_api — team resource draft review queue.

Drafts are the HITL boundary for team as-code changes: producers can propose;
approval applies through existing deterministic writers.
"""
from __future__ import annotations

from mcp.server.fastmcp import Context

import team_drafts as DRAFTS


TOOLS = frozenset({
    "team_draft_create", "team_draft_list", "team_draft_get",
    "team_draft_decide", "team_draft_apply",
})


def register(mcp, *, io, persona=None, tools=None):
    enabled = TOOLS if tools is None else (TOOLS & set(tools))

    async def team_draft_create(kind: str, title: str, reason: str,
                                effect: str | None = None,
                                name: str | None = None,
                                target_scope: str | None = None,
                                body: str | None = None,
                                skill_content: str | None = None,
                                description: str | None = None,
                                role: str | None = None,
                                hand: str = "*",
                                project_scope: str = "*",
                                division: str = "engineering",
                                source: str = "learn_session",
                                created_by: str = "hand",
                                project: str = "one-creator",
                                ctx: Context | None = None) -> dict:
        """创建一个 team_resource_draft,不改 team 真相源。

        kind 可为 skill_candidate/mcp_candidate/plugin_candidate/command_candidate/hook_candidate/
        role_candidate/binding_change/scope_change/retirement_candidate/team_suggestion。
        skill_candidate 需要 name+skill_content;其它可 apply 的 team draft 需要 name+target_scope+body。
        """
        return await io(DRAFTS.create_draft, kind, title, reason, effect or "",
                        name=name, target_scope=target_scope, body=body,
                        skill_content=skill_content, description=description,
                        role=role, hand=hand, project_scope=project_scope,
                        division=division, source=source, created_by=created_by,
                        project=project)

    async def team_draft_list(status: str | None = "pending",
                              include_legacy: bool = True,
                              ctx: Context | None = None) -> dict:
        """列出 team resource draft 的有界决策摘要。

        默认只列 pending,并把旧 candidates/suggestions 适配进来；完整 body/skill_content
        只由 team_draft_get 按单条读取，避免 inbox 一次灌入全部候选正文。
        """
        return await io(DRAFTS.list_drafts, status, include_legacy)

    async def team_draft_get(draft_id: str, ctx: Context | None = None) -> dict:
        """读取单条 team_resource_draft 完整详情，含可 apply 的 body/skill_content。"""
        return await io(DRAFTS.get_draft, draft_id)

    async def team_draft_decide(draft_id: str, decision: str,
                                decided_by: str = "founder",
                                note: str | None = None,
                                approval_ref: str | None = None,
                                approval_choice: str | None = None,
                                approval_source: str | None = None,
                                ctx: Context | None = None) -> dict:
        """审批 team_resource_draft: approve 会立即 apply; dismiss/revise 只改状态。"""
        return await io(DRAFTS.decide, draft_id, decision, decided_by, note,
                        approval_ref, approval_choice, approval_source)

    async def team_draft_apply(draft_id: str,
                               decided_by: str = "founder",
                               note: str | None = None,
                               approval_ref: str | None = None,
                               approval_choice: str | None = None,
                               approval_source: str | None = None,
                               ctx: Context | None = None) -> dict:
        """直接 apply 已审 draft 的兜底工具;正常 UI 用 team_draft_decide(approve)。"""
        return await io(DRAFTS.apply_draft, draft_id, decided_by, note,
                        approval_ref, approval_choice, approval_source)

    for fn, name in (
        (team_draft_create, "team_draft_create"),
        (team_draft_list, "team_draft_list"),
        (team_draft_get, "team_draft_get"),
        (team_draft_decide, "team_draft_decide"),
        (team_draft_apply, "team_draft_apply"),
    ):
        if name in enabled:
            fn.__name__ = name
            mcp.tool()(fn)
