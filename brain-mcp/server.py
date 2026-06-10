#!/usr/bin/env python3
"""brain-mcp · MCP server — one-creator's brain, exposed to Claude Code over MCP.

Slice 1 = kanban (the orchestration spine). Interactive CC (② flat Max) attaches
via `claude mcp add` and pulls/updates work cards through these tools. The board
is the SAME hermes_cli.kanban_db the dispatcher + webui use — one source of truth.

Direction-B realization (ADR 0002): CC is the center; this is the brain offered
as a tool. Reasoning lives in CC (②) / future Hermes-on-LKEAP think tools (①) —
NEVER `claude -p` (③). These kanban tools make no model call at all (Zone 0).

Transport (OC_MCP_TRANSPORT):
  stdio (default) — same-host / selftest.
  http            — streamable-HTTP service for ROAMING CC (Mac / remote Ubuntu)
                    that cannot read local files. Bound to the Ubuntu Tailscale IP
                    by docker (zero public surface); tailnet membership = auth, no
                    token (same as the Windows bridge). NEVER a public domain.
Run (service):  OC_MCP_TRANSPORT=http python /one-creator/brain-mcp/server.py
Wire (remote):  claude mcp add brain-mcp --transport http \
                    http://<UBUNTU_TS_IP>:8930/mcp
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # local import
import kanban_tools as K  # noqa: E402
import think_tools as T  # noqa: E402

from mcp.server.fastmcp import FastMCP  # noqa: E402

# Transport (ADR 0002 + 漫游 CC 决策):stdio=同机/selftest;http=streamable-HTTP 服务,
# 供 Mac/远程 Ubuntu 的 CC 经 Tailscale 连。容器内绑 0.0.0.0,docker 只发布在 Ubuntu
# 的 Tailscale IP 上(零公网面);tailnet 成员即鉴权,无 token。绝不上公网域名。
_TRANSPORT = os.environ.get("OC_MCP_TRANSPORT", "stdio").lower()
_HOST = os.environ.get("OC_MCP_HOST", "127.0.0.1")
_PORT = int(os.environ.get("OC_MCP_PORT", "8930"))

mcp = FastMCP("brain-mcp", host=_HOST, port=_PORT)


@mcp.tool()
def kanban_list_ready(board: str | None = None,
                      assignee: str | None = None,
                      limit: int = 20) -> dict:
    """List READY kanban cards (the work queue). Optional assignee/board filter.
    Use this to find the next card to work on."""
    return K.list_ready(board=board, assignee=assignee, limit=limit)


@mcp.tool()
def kanban_list(status: str | None = None, board: str | None = None,
                assignee: str | None = None, limit: int = 50) -> dict:
    """List cards by STATUS (ready / blocked / running / done / triage; None = all).
    Optional board/assignee filter. Use this to see blocked or in-progress cards —
    kanban_list_ready only shows the ready queue."""
    return K.list_cards(status=status, board=board, assignee=assignee, limit=limit)


@mcp.tool()
def kanban_boards() -> dict:
    """List all kanban boards and which one is current (e.g. 'default', 'monge-ai').
    Use this to discover or choose a board before listing/working cards."""
    return K.boards()


@mcp.tool()
def kanban_get(task_id: str, board: str | None = None) -> dict:
    """Read a card's full detail: title, body, assignee, status, the results of its
    done parents (upstream context), and all comments. Read this before acting."""
    return K.get(task_id, board=board)


@mcp.tool()
def kanban_claim(task_id: str, board: str | None = None,
                 claimer: str = "claude-code") -> dict:
    """Atomically take a READY card (ready->running) so you own it before working."""
    return K.claim(task_id, board=board, claimer=claimer)


@mcp.tool()
def kanban_comment(task_id: str, body: str, board: str | None = None,
                   author: str = "claude-code") -> dict:
    """Append a progress / decision note to a card (audit trail)."""
    return K.comment(task_id, body, board=board, author=author)


@mcp.tool()
def kanban_complete(task_id: str, result: str, summary: str | None = None,
                    board: str | None = None) -> dict:
    """Finish a card (->done) and record the result (e.g. 'PR #123: …')."""
    return K.complete(task_id, result, summary=summary, board=board)


@mcp.tool()
def kanban_block(task_id: str, reason: str, board: str | None = None) -> dict:
    """Block a card (->blocked) when you hit a HITL gate / irreversible action /
    uncertainty. Stops the card and surfaces it for the founder to decide."""
    return K.block(task_id, reason, board=board)


# ── slice 3 · think tools — reasoning on engine ① (LKEAP), NEVER Anthropic/③ ──
# These FRONT-LOAD work on the cheap brain so the founder's in-loop CC time (②) is
# pure leverage. PURE reasoning: they return a plan/decision, write nothing — hand
# the output to the kanban_* tools above to stage cards. (ADR 0002 slice 3.)

@mcp.tool()
def think_decompose_goal(goal: str, context: str | None = None,
                         roles: list[str] | None = None,
                         max_subtasks: int = 8) -> dict:
    """Break a high-level GOAL into ordered, dependency-aware subtasks, reasoning on
    the brain's cheap engine ① (LKEAP), not Anthropic. Returns a plan (seq, title,
    rationale, role, depends_on, hitl_gate, acceptance); writes nothing. Use this to
    pre-chew a goal, then create cards with kanban_* from the returned subtasks."""
    return T.decompose_goal(goal, context=context, roles=roles, max_subtasks=max_subtasks)


@mcp.tool()
def think_route_task(title: str, body: str | None = None,
                     roles: list[str] | None = None) -> dict:
    """Route a task to the best role + recommend execution engine + flag HITL,
    reasoning on engine ① (LKEAP). Engine rec follows ADR 0002: think→①,
    execute→② interactive CC, ③ avoided for routine. Returns assignee_role, engine,
    hitl_gate, gate, rationale."""
    return T.route_task({"title": title, "body": body or ""}, roles=roles)


if __name__ == "__main__":
    if _TRANSPORT == "http":
        mcp.run(transport="streamable-http")   # 服务:漫游 CC 经 tailnet 连
    else:
        mcp.run()                              # stdio:同机 / selftest
