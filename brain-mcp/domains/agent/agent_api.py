"""brain-mcp - intent/cockpit/agent_api: the MCP surface (cockpit-only) that
relays through the Hermes Gateway.

General principle (see design doc `docs/design/agent-relay.md` sec 0): the
cockpit relays LLM-needing ad-hoc Q&A/runs through Brain to the resident
Hermes Provider. Hermes may only use Brain MCP business surfaces it has
been authorized for; it holds no Storage data and no business authority.

Thin binding: shape validation + error mapping + `io` marshaling. All
business logic lives in `gateway_client` / `gateway_events`.

* Surface ownership: see `kernel/boundary/persona.py::AGENT_INTENTS` --
this lives only in `COCKPIT_ONLY`, restricted to the authenticated
founder. Panel no longer has an LLM on its side, so putting this into
`PANEL_SURFACE` instead would be equivalent to wiring an injection
surface directly into the execution surface. This surface is for humans
only.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

try:
    from mcp.server.fastmcp import Context
except ModuleNotFoundError:
    Context = object

import persona as PERSONA
import gateway_client
import gateway_events
import mutation_contract as MUTATION
from gateway_errors import GatewayError


def _error(error):
    return {"ok": False, "error": {"code": error.code, "message": str(error)}}


def register(mcp, *, io, persona=None, tools=None):
    allowed = set(tools or PERSONA.AGENT_INTENTS)

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    async def invoke(fn, *args, **kwargs):
        try:
            return await io(fn, *args, **kwargs)
        except GatewayError as error:
            # * The four failure modes must stay distinguishable (see design
            #   doc sec 6). Collapsing them into one generic "something went
            #   wrong" is the easiest -- and most expensive -- mistake to make
            #   on this path: not configured / empty key / network unreachable
            #   / run failed each call for a completely different action.
            return _error(error)
        except Exception as error:  # noqa: BLE001 -- don't leak internal detail across the boundary
            return {"ok": False, "error": {
                "code": "gateway-runtime-unavailable",
                "message": "Gateway 中继不可用:%s" % type(error).__name__,
            }}

    def guard(name):
        return None if PERSONA.is_orchestrator() else PERSONA.denied(name)

    @expose("agent_run_start")
    async def agent_run_start(message: str, session_id: Optional[str] = None,
                              workspace: Optional[str] = None, profile: Optional[str] = None,
                              model: Optional[str] = None, provider: Optional[str] = None,
                              toolsets: Optional[List[str]] = None,
                              metadata: Optional[Dict[str, Any]] = None,
                              ctx: Optional[Context] = None) -> dict:
        """Start one Hermes agent run through the Gateway and return its run_id.

        The agent has the full backend toolset (shell, files, MCP, subagents). This is the
        only surface that can actually DO things — the cockpit itself only navigates and explains.
        Poll agent_run_observe with the returned cursor to stream events.
        """
        denied = guard("agent_run_start")
        if denied:
            return denied
        result = await invoke(gateway_client.start_run, message, session_id, workspace,
                              profile, model, provider, toolsets, metadata)
        if isinstance(result, dict) and result.get("ok") is False:
            return result
        return {"ok": True, "run": gateway_events.shape_run(result)}

    @expose("agent_run_observe")
    async def agent_run_observe(run_id: str, cursor: Optional[str] = None,
                                ctx: Optional[Context] = None) -> dict:
        """Fetch the next batch of run events after `cursor`. Poll this; it is not a stream.

        The Gateway itself exposes events as a cursor-paged JSON GET, not SSE — so this tool
        mirrors that shape honestly. The cursor is an opaque upstream handle: pass back what
        you got, never construct one. Events replay at-least-once; dedupe on run_id+seq.
        """
        denied = guard("agent_run_observe")
        if denied:
            return denied
        result = await invoke(gateway_client.observe_run, run_id, cursor)
        if isinstance(result, dict) and result.get("ok") is False:
            return result
        return {"ok": True, **gateway_events.shape_observe(result)}

    @expose("agent_run_status")
    async def agent_run_status(run_id: str, ctx: Optional[Context] = None) -> dict:
        """Read one run's reconnect metadata: status, last_event_id, pending approval/clarify ids."""
        denied = guard("agent_run_status")
        if denied:
            return denied
        result = await invoke(gateway_client.get_run, run_id)
        if isinstance(result, dict) and result.get("ok") is False:
            return result
        return {"ok": True, "run": gateway_events.shape_run(result)}

    @expose("agent_run_cancel")
    async def agent_run_cancel(run_id: str, ctx: Optional[Context] = None) -> dict:
        """Request graceful cancellation. A terminal event follows on the event stream."""
        denied = guard("agent_run_cancel")
        if denied:
            return denied
        result = await invoke(gateway_client.cancel_run, run_id)
        return result if isinstance(result, dict) and result.get("ok") is False else {"ok": True}

    @expose("agent_run_approve")
    async def agent_run_approve(run_id: str, approval_id: str, choice: str,
                                ctx: Optional[Context] = None) -> dict:
        """Answer a pending approval. choice is once | session | deny.

        `always` is deliberately NOT accepted: it writes a cross-session persistent allowlist,
        i.e. one click permanently widens a shell-capable agent. Same reason there is no YOLO.
        """
        denied = guard("agent_run_approve")
        if denied:
            return denied
        with MUTATION.approval_context(
                approval_ref="%s/%s" % (run_id, approval_id),
                approval_choice=choice,
                approval_source="agent-run"):
            result = await invoke(gateway_client.respond_approval, run_id, approval_id, choice)
        return result if isinstance(result, dict) and result.get("ok") is False else {"ok": True}

    @expose("agent_run_clarify")
    async def agent_run_clarify(run_id: str, clarify_id: str, response: str,
                                ctx: Optional[Context] = None) -> dict:
        """Answer a mid-run clarification question so the agent can continue."""
        denied = guard("agent_run_clarify")
        if denied:
            return denied
        result = await invoke(gateway_client.respond_clarify, run_id, clarify_id, response)
        return result if isinstance(result, dict) and result.get("ok") is False else {"ok": True}

    @expose("agent_run_message")
    async def agent_run_message(run_id: str, message: str, mode: str = "steer",
                                ctx: Optional[Context] = None) -> dict:
        """Send input into a running run. mode=steer injects at the next tool boundary
        without interrupting; mode=queue runs it after the current turn finishes."""
        denied = guard("agent_run_message")
        if denied:
            return denied
        result = await invoke(gateway_client.queue_message, run_id, message, mode)
        return result if isinstance(result, dict) and result.get("ok") is False else {"ok": True}
