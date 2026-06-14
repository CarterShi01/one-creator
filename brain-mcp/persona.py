"""brain-mcp · persona gate — enforce ADR 0011 "hand 面失明" at the MCP surface.

ADR 0009 made Hermes the native single-writer/orchestrator (it does NOT consume
brain-mcp's MCP — its mcp_servers = playwright/a-*/lark/notion, not brain-mcp). So
brain-mcp's MCP surface is consumed ONLY by external HANDS (CC/Codex). ADR 0011 says
the hand must be 失明 (can't see the whole board/team) + can't write structure.

Mechanism (minimal, zero Hermes intrusion): the service runs as ONE persona, set by
env `OC_MCP_PERSONA` (default `hand`). Orchestrator-only tools (whole-board/whole-team
visibility + control) early-return DENIED unless persona=orchestrator. To get the fat
surface, run a SECOND brain-mcp instance with OC_MCP_PERSONA=orchestrator on its own
tailnet port (for a founder orchestrator-CC); the default hand service stays thin.

Why a guard (not just deleting the tools): the orchestrator persona genuinely needs
them; gating keeps one codebase, default-thin, opt-in-fat.
"""
import os

# Tools that expose whole-board / whole-team visibility or control-structure writes —
# NOT for a report-only hand (ADR 0011). Listed here for doc/test; enforced per-tool.
ORCHESTRATOR_ONLY = frozenset({
    "kanban_list_ready",  # all ready cards (any assignee) — hand uses my_work instead
    "kanban_list",        # whole board, any status — board-wide visibility
    "kanban_boards",      # all boards
    "kanban_cancel",      # board-side cancel/supersede = orchestrator/Hermes, not hand
    "roster_query",       # whole 23×11 roster — hand suggests a role via report, not this
    "team_manifest",      # whole super-team discovery
    "kanban_sweep",       # deterministic housekeeping (reclaim/promote)
    "kanban_digest",      # per-turn board refresh for the orchestrator
    "plan_commit",        # ADR 0020:把审过的计划落成看板卡=控制结构写入=单写者动作,只 founder 座舱面
    # reflux v2(ADR 0021 2026-06-14 修订):reflux_replay 工具已删(reflect 改由 native cron 脚本用
    # AIAgent skip_memory=False 驱动,不再是 MCP 工具)→ 不再有这条编排门。
})

# What the HAND keeps (thin surface), for reference/doc:
HAND_SURFACE = frozenset({
    "my_work", "kanban_claim", "kanban_get", "kanban_comment", "kanban_complete",
    "kanban_block", "kanban_check", "report",
    "notebook_search", "notebook_read", "memory_search", "memory_read",
    # ADR 0020 交互面落手:手能"请求规划"(decompose 草案,写 NOTHING)+"咨询大脑"(只读决策信息)。
    # 这不破 0011 失明的真意(手仍不能写 board 结构;落卡=plan_commit 归编排面)。
    "plan_request", "consult",
    # ADR 0021 学习回流:手在会话末把高价值学习写进可移植项目记忆(不锁 CC 本地)。只读不碰 board 结构。
    "reflux_deposit",
    # memory_write/list/ingest_adr: 待定(归属未定),暂不在此分类
})


def persona():
    return os.environ.get("OC_MCP_PERSONA", "hand").strip().lower()


def is_orchestrator():
    return persona() == "orchestrator"


def denied(tool_name):
    """The early-return payload for an orchestrator-only tool called on a hand surface."""
    return {
        "error": "orchestrator-only",
        "tool": tool_name,
        "reason": "本工具属编排面,不在 report-only 手面(ADR 0011 hand 失明)。"
                  "手用 my_work 拉自己的卡、kanban_get 读本卡;整板/整 team 视野与控制结构归 OC/Hermes。",
        "persona": persona(),
        "hint": "需编排面工具 → 连 OC_MCP_PERSONA=orchestrator 的 brain-mcp 实例。",
    }
