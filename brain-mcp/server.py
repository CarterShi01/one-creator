#!/usr/bin/env python3
"""brain-mcp · MCP server — one-creator's brain, exposed to Claude Code over MCP.

Slice 1 = kanban (the orchestration spine). Interactive CC (② flat Max) attaches
via `claude mcp add` and pulls/updates work cards through these tools. The board
is the SAME hermes_cli.kanban_db the dispatcher + webui use — one source of truth.

Direction-B realization (ADR 0002): CC is the center; this is the brain offered
as a tool. Reasoning lives in CC (②) / future Hermes-on-LKEAP think tools (①) —
NEVER `claude -p` (③). These kanban tools make no model call at all (Zone 0).

Transport: stdio. In the hermes-agent container, hermes_cli + fastmcp are present.
Run:   python /one-creator/brain-mcp/server.py
Wire:  claude mcp add brain-mcp -- docker compose exec -T hermes-agent \
                                    python /one-creator/brain-mcp/server.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # local import
import kanban_tools as K  # noqa: E402

from mcp.server.fastmcp import FastMCP  # noqa: E402

mcp = FastMCP("brain-mcp")


@mcp.tool()
def kanban_list_ready(board: str | None = None,
                      assignee: str | None = None,
                      limit: int = 20) -> dict:
    """List READY kanban cards (the work queue). Optional assignee/board filter.
    Use this to find the next card to work on."""
    return K.list_ready(board=board, assignee=assignee, limit=limit)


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


if __name__ == "__main__":
    mcp.run()
