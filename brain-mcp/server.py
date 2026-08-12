#!/usr/bin/env python3
"""brain-mcp - MCP server: one-creator's brain, exposed to Claude Code over MCP.

Three-tier cut: this file is a thin assembler, registering L2 intent
modules conditionally by persona; every actual tool body lives in a
capability module, each a thin wrapper over the L3 adapter layer. The
brain is the sole write entry point for card mutation - a hand submits
actions through the intent surface, never writing storage authority directly.

Project scoping: project is the sole scoping axis. Every card tool
resolves its target board from the requested project - explicit
project/board first, then MCP roots (CC's launch directory to the git
repo root to a slug), then an error.

Surface: which layer gets registered is resolved by a dedicated
surface-for(principal, role) function, no longer persona's own
orchestrator/hand binary split. The source of truth is the surface
module itself (principal scope, auditing, fail-closed). Backward
compatible: setting only the legacy persona env variable still derives
a role (orchestrator to cockpit, hand to worker), so the existing
two-instance deployment (a worker instance with nine execution intents,
a cockpit instance with team tools plus demoted primitives) needs no
changes. principal comes from its own env variable, defaulting to
founder; an unauthorized principal requesting the cockpit role fails
closed down to the hand surface. Full role-in-URL (one process serving
different surfaces per connection) awaits multi-mount support and isn't
done in this step.

Transport: stdio by default for same-host use and selftests; http for a
roaming client, bound to a private tailnet IP with zero public surface.
"""
import asyncio
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # local import
import _paths  # noqa: F401,E402  (adds subdirectories to sys.path)
import persona as PERSONA  # noqa: E402  (persona decides which layer gets registered)
import tool_audit as TOOL_AUDIT  # noqa: E402  (who called which tool; off by default)
import work_api  # noqa: E402   (the execute cut)
import squad_api  # noqa: E402  (per-project squad centralized read/write;
# cockpit surface — enabling/disabling a squad is a founder action, and
# doesn't break the worker's nine-intent blindness; whether worker
# just-in-time materialization needs its own read tool is still open)
import learn_api  # noqa: E402  (the learn cut)
import architecture_api  # noqa: E402 (system-wide architecture queries, read-only)
import recall_api  # noqa: E402 (the recall cross-cut, read-only)
import notebook_api  # noqa: E402 (the notebook inbox write surface, cockpit/bot only)
import memory_api  # noqa: E402 (the central memory space's write-back path for hand-side cache)
import desk_api  # noqa: E402 (a principal-scoped central file space)
import context_read  # noqa: E402 (dynamic body reads: memory/runlog/artifact stable-ref, read-only)
import context_resources_api  # noqa: E402 (MCP resource primitives for the same context batch)
import team_resources_api  # noqa: E402 (disclosure-plane ①:team:// stable read resources)
import project_resources_api  # noqa: E402 (disclosure-plane:project:// stable read resources)
import goal_resources_api  # noqa: E402 (disclosure-plane:area:// + goal:// stable read resources)
import board_resources_api  # noqa: E402 (disclosure-plane ①:board:// stable read resources)
import notebook_resources_api  # noqa: E402 (disclosure-plane ①:notebook:// stable read resources)
import team_read  # noqa: E402  (the resource-center pattern: read-only team
# consultation, readable by any hand)
import dispatch  # noqa: E402   (the control-center pattern: team writes/
# orchestration for commit/discuss, cockpit-only)
import declare_api  # noqa: E402 (declaration-layer writes for project/team
# upsert, reusing the shared applier)
import team_draft_api  # noqa: E402 (team resource drafts, the shared human-curation queue)
import profile_ask  # noqa: E402 (the cockpit consult surface: a synchronous
# named-profile question, cockpit-only)
import cockpit_api  # noqa: E402 (demoted primitives plus housekeeping, cockpit-only)
import records_api  # noqa: E402 (the metadata-only receipt index, cockpit-only)
import sessions_api  # noqa: E402 (the L2 session index, cockpit-only,
# deliberately excluded from the bot surface)
import agent_api  # noqa: E402 (the gateway relay: everything asking or
# directing the system to act routes through here to the backend, cockpit-only)
import cron_api  # noqa: E402 (scheduled jobs: body/run history/write
# actions, cockpit-only, never on the bot surface)
import users_api  # noqa: E402 (platform accounts: open/disable/kick, owner-cockpit-only)
import hands_api  # noqa: E402 ("my hands" — self-service issuance/
# revocation of a user's own machine admission tokens)
import workitem_api  # noqa: E402 (the business WorkItem plus its root-card
# binding saga)
import project_intent_api  # noqa: E402 (a project's internal normative intent graph)
import surface as SURFACE  # noqa: E402  (a capability manifest keyed on
# principal plus role, replacing persona's env-based binary split)
import wiring as WIRING  # noqa: E402  (Composition root: kernel ports → domain implementations)
import bundle_routes  # noqa: E402  (a read-only distribution endpoint, used
# by a hand-side client to pull its own equipment)
import cockpit_routes  # noqa: E402  (the human-facing data endpoint, read-only,
# fetched by the public panel through the tunnel)
import admission_routes  # noqa: E402  (the admission list, read-only, used by
# the gateway itself — never part of the gateway's own allowlist)
import audit as AUDIT  # noqa: E402  (cross-domain call auditing, an ASGI
# middleware layer touching no tool implementation)

from mcp.server.fastmcp import FastMCP  # noqa: E402

_TRANSPORT = os.environ.get("OC_MCP_TRANSPORT", "stdio").lower()
_HOST = os.environ.get("OC_MCP_HOST", "127.0.0.1")
_PORT = int(os.environ.get("OC_MCP_PORT", "8930"))


# offloading blocking data operations off the single asyncio event loop.
# The MCP framework runs async tools directly on the event loop, and a
# handler that blocks there (a database write waiting on a lock, slow
# file/HTTP I/O) head-of-line-blocks the entire server, hanging unrelated
# concurrent calls too. This helper runs the blocking sync call in a
# worker thread instead, keeping the loop responsive, and retries a
# transient locked-database error. Injected into each capability
# module's own register call, so every intent body routes blocking
# calls through it uniformly
async def _io(fn, *args, **kwargs):
    last = None
    for attempt in range(3):
        try:
            return await asyncio.to_thread(fn, *args, **kwargs)
        except sqlite3.OperationalError as e:  # noqa: PERF203
            last = e
            if "database is locked" in str(e).lower() and attempt < 2:
                await asyncio.sleep(0.2 * (attempt + 1))
                continue
            raise
    raise last


mcp = FastMCP("brain-mcp", host=_HOST, port=_PORT)

# records who called which tool, when. Off by default, enabled only
# explicitly. An existing HTTP-level audit only records the request
# path, and every MCP request shares the same path, so it can't answer
# what was actually called. This is the one seam that matters: wrapping
# the tool-registration decorator once covers every intent, with zero
# intrusion into any tool's own implementation
TOOL_AUDIT.instrument(mcp)
# after the storage cutover, the service process has no legacy business-
# data fallback. A test that needs isolation should call the wiring
# function directly and inject a temporary store; the real MCP server
# always requires an activated storage layer
WIRING.wire(required_storage=True)

# conditional registration, the seam of the three-tier cut: registers a
# capability manifest resolved by principal and role.
# resolves which (principal, role) this instance represents. Backward
# compatible: setting only the legacy persona env variable still derives
# a role (orchestrator to cockpit, hand as the default to worker), so the
# existing two-instance deployment needs no changes.
# The source of truth is the surface module, replacing persona's own
# binary split; fail-closed: an unauthorized principal requesting cockpit
# is downgraded to the hand surface by the surface module itself. Full
# role-in-URL (one process serving different surfaces per connection)
# awaits multi-mount support
_principal = os.environ.get("OC_MCP_PRINCIPAL", "founder").strip().lower()
_role = os.environ.get("OC_MCP_ROLE", "").strip().lower() or (
    "cockpit" if PERSONA.persona() == "orchestrator" else "worker")
_surface = SURFACE.surface_for(_principal, _role)
_is_cockpit = SURFACE.is_cockpit(_principal, _role)
_per = "orchestrator" if _is_cockpit else "hand"   # capability modules
# still branch on this internally (a persona-aware recall, for example)


def _register_mcp_resources(api_module, label, **kwargs):
    try:
        return api_module.register(mcp, io=_io, principal=_principal, role=_role, **kwargs)
    except context_resources_api.ResourceSurfaceUnavailable:
        if os.environ.get("OC_MCP_ALLOW_NO_RESOURCES") != "1":
            raise
        print("[brain-mcp] ⚠ %s Resources 面缺席(OC_MCP_ALLOW_NO_RESOURCES=1 显式放行)"
              % label, file=sys.stderr, flush=True)
        return None

# each capability group is assembled by surface; the panel surface no
# longer has to inherit the entire hand surface
if PERSONA.WORK_INTENTS <= _surface:
    work_api.register(mcp, io=_io, persona=_per)
if PERSONA.LEARN_INTENTS <= _surface:
    learn_api.register(mcp, io=_io, persona=_per)
if PERSONA.RECALL_INTENTS <= _surface:
    recall_api.register(mcp, io=_io, persona=_per)
    architecture_api.register(mcp, io=_io, persona=_per)
# the notebook surface: writing goes to the cockpit and panel bot, never
# to a hand — a hand's own output writes to project memory through a
# separate deposit path, since personal notes are the founder's own
# asset, not something an executing hand writes to.
# reading is already registered on the cockpit surface by the recall
# module; the bot surface needs only the notebook piece, not the whole
# recall group, so it's registered here by intersection and deduplicated
# against what's already registered
_notebook_tools = set(PERSONA.BOT_NOTEBOOK & _surface)
if PERSONA.RECALL_INTENTS <= _surface:
    _notebook_tools -= {"recall_notebook"}
if _notebook_tools:
    notebook_api.register(mcp, io=_io, persona=_per, tools=frozenset(_notebook_tools))
if "recall_board" in _surface:
    _register_mcp_resources(board_resources_api, "Board")
if "recall_notebook" in _surface:
    _register_mcp_resources(notebook_resources_api, "Notebook")
# the central memory space. Gated with an intersection rather than a
# subset check — the same lesson learned repeatedly elsewhere: when a
# surface contains only a subset, a subset check fails whole-group
# registration entirely, and it fails silently
if PERSONA.MEMORY_SPACE & _surface:
    memory_api.register(mcp, io=_io, persona=_per,
                        tools=PERSONA.MEMORY_SPACE & _surface)
if PERSONA.DESK & _surface:
    desk_api.register(mcp, io=_io, principal=_principal, role=_role,
                      tools=PERSONA.DESK & _surface)
if PERSONA.CONTEXT <= _surface:
    context_read.register(mcp, io=_io, principal=_principal, role=_role)
    # the correct primitive for the same thing. An older tool-shaped
    # version (above) is kept for a transition period, since its
    # signature is a contract with the panel; deployment order always
    # brings up core before cockpit, and the old version is removed once
    # the panel has migrated. A missing resource primitive is a
    # deployment fault and raises loudly, never silently dropping a
    # surface (which would masquerade as "nothing here"). An explicit
    # opt-out is kept for the case of bringing up a service on an older
    # MCP version before fixing it — absence must always be a deliberate
    # action, never a silent gap
    _register_mcp_resources(
        context_resources_api, "Context",
        extra_resource_modules=(team_resources_api.team_resources,
                                project_resources_api.project_resources,
                                goal_resources_api.goal_resources,
                                board_resources_api.board_resources,
                                notebook_resources_api.notebook_resources,
                                project_intent_api.project_intent_resources))
# read-only team consultation, readable by any hand — reading team truth
# isn't on the execution path and doesn't violate blindness.
# the resource-center pattern: team itself is a resource
if PERSONA.READ_TEAM <= _surface:
    team_read.register(mcp, io=_io, persona=_per)
    _register_mcp_resources(team_resources_api, "Team")
if PERSONA.DECLARE <= _surface:
    _register_mcp_resources(project_resources_api, "Project")
    _register_mcp_resources(goal_resources_api, "Goal")
# WorkItem is the sole cockpit-facing object for business change. The
# bot gets create only; the hand surface gets the three intake tools;
# the founder cockpit gets the full business surface. Gated by the
# broader WorkItem intent set rather than the bot-specific one — the
# latter contains only create, and a surface containing get/list but not
# create would fail registration entirely (registration set diverging
# from the surface fails a dedicated selftest). The real narrowing
# happens through the tools intersection below
if PERSONA.WORKITEM_INTENTS & _surface:
    workitem_api.register(mcp, io=_io, principal=_principal, role=_role,
                          tools=PERSONA.WORKITEM_INTENTS & _surface)
# project intent: an ask-only tool gets the read surface; a dream tool
# and mutations stay cockpit-only. Real narrowing happens through the
# tools intersection
_project_intent_tools = PERSONA.PROJECT_INTENT_INTENTS & _surface
if _project_intent_tools:
    project_intent_api.register(mcp, io=_io, principal=_principal, role=_role,
                                tools=_project_intent_tools)
# the distribution endpoint: read-only, used by a hand-side client to
# pull its own equipment. Served on every surface, since the bundle
# carries no secrets and stays inside the private tailnet; it occupies
# no MCP tool surface and doesn't break blindness
bundle_routes.register(mcp)
# the human-facing data endpoint, read-only, fetched by the public API
# layer through the tunnel. Same non-interference with the MCP tool
# surface and blindness; internally reuses the same snapshot module used elsewhere
cockpit_routes.register(mcp)
# the admission list, read-only, used by the public gateway to validate
# a hand's token. Replaces an earlier mailbox mechanism that pushed to a
# bus and fetched via git, pure leftover complexity for carrying a list
# of hashes.
# it is not in the gateway's own allowlist — this is something the
# gateway itself needs, not something offered to a hand
admission_routes.register(mcp)
# planning (hand surface) plus discussion (cockpit-only) and squad
# management (cockpit-only). The control-center pattern: planning and
# discussion route through the dispatch module.
#
# the gate key must be a union intersected with the surface, never a
# plain subset check. Moving team_commit onto the hand surface once made
# a subset check against the original team-intent set always false on
# the hand surface (it lacks team_discuss), so the entire dispatch group
# failed to register, and team_commit simply never appeared on the wire.
# This is the same trap hit repeatedly — a surface definition changes
# but registration doesn't follow, and it fails silently, the same
# lesson as WorkItem, cron, and agent: when a surface contains only a
# subset, a subset check fails whole-group registration, and real
# narrowing must be left to the tools intersection instead.
# squad must be judged separately: it used to ride along on team's own
# gate, and that gate now holds true on the hand surface too - riding
# along would leak squad's own tools onto the hand surface as a side
# effect. It gets its own dedicated key instead of borrowing team's
_dispatch_tools = (PERSONA.PLAN_INTENTS | PERSONA.TEAM_INTENTS) & _surface
if _dispatch_tools:
    dispatch.register(mcp, io=_io, persona=_per, tools=_dispatch_tools)
if PERSONA.SQUAD <= _surface:
    squad_api.register(mcp, io=_io, persona=_per)
# declaration-layer writes: project and team upsert, closing a gap left
# on the tunnel path by an earlier design. The implementation reuses the
# same applier used elsewhere, shared by both the bus path and the tunnel path
if PERSONA.DECLARE <= _surface:
    declare_api.register(mcp, io=_io, persona=_per)
if PERSONA.TEAM_DRAFTS & _surface:
    team_draft_api.register(mcp, io=_io, persona=_per, tools=PERSONA.TEAM_DRAFTS & _surface)
# the named-profile surface: read-only consultation plus explicit
# management; the profile/task/resource closed sets are validated inside
# the registration call itself
if PERSONA.CONSULT <= _surface:
    profile_ask.register(mcp, io=_io, persona=_per)
# raw board and housekeeping primitives, gated by intersection rather
# than a subset check, the same recurring lesson.
#
# after a non-happy-path change, the hand surface also gained two of
# these (cancel/comment, a symmetric pair to create). An earlier
# if/elif written as two separate subset checks made both branches false
# on the hand surface (only two of thirteen primitives were present, and
# the second check wasn't a subset match either), so the whole module
# failed to register and those two tools simply never appeared on the
# wire — a third occurrence of the exact same trap: the surface
# definition changed correctly but registration didn't follow, and it
# failed silently
_primitive_tools = (PERSONA.DEMOTED | PERSONA.BOT_PRIMITIVES) & _surface
if _primitive_tools:
    cockpit_api.register(mcp, io=_io, persona=_per, tools=_primitive_tools)
_record_tools = (PERSONA.RECORDS | PERSONA.APPROVAL) & _surface
if _record_tools:
    records_api.register(mcp, io=_io, persona=_per, tools=_record_tools)
# the session index is registered as one whole group, never a partial
# subset given to the bot the way records are — letting a model delete
# your own history has no upside, only another attack surface
if PERSONA.SESSIONS & _surface:
    sessions_api.register(mcp, io=_io, persona=_per, tools=PERSONA.SESSIONS & _surface)
# scheduled jobs: on-demand body, run history, write actions. Gated by
# intersection rather than subset, the same lesson. The cron intent set
# is deliberately excluded from the panel surface, so this is always
# false under a bot persona — intentional
if PERSONA.CRON_INTENTS & _surface:
    cron_api.register(mcp, io=_io, persona=_per, tools=PERSONA.CRON_INTENTS & _surface)
# the agent relay: both the action bot and a CLI's own gateway to asking
# the system route through the same backend. Gated by intersection, the
# same lesson; different surfaces are narrowed with their own tools intersection
if PERSONA.AGENT_INTENTS & _surface:
    agent_api.register(mcp, io=_io, persona=_per, tools=PERSONA.AGENT_INTENTS & _surface)
# platform accounts: opening, disabling, kicking. Gated by intersection.
# Account administration is excluded from the panel surface entirely - a
# compromised public panel process's blast radius must never include
# opening an account. An account-activation tool sits in a separate
# public set, deliberately requiring no identity (someone using an
# invite code to set a password has no identity yet by definition); its
# defense is the invite code itself. The owner-only check for
# administration lives inside the accounts module's own tool body
if PERSONA.USER_INTENTS & _surface:
    users_api.register(mcp, io=_io, persona=_per, tools=PERSONA.USER_INTENTS & _surface)
# "my hands": a different tier from account administration - the latter
# creates a person and stays off the public surface, this one issues a
# key and is given to it. The criterion is documented above the hand-
# intent set itself
if PERSONA.HAND_INTENTS & _surface:
    hands_api.register(mcp, io=_io, persona=_per, tools=PERSONA.HAND_INTENTS & _surface)


if __name__ == "__main__":
    if _TRANSPORT == "http":
        # once the tunnel is live, this receives calls from the public
        # gateway - the audit middleware wraps the outermost layer, seeing
        # every request from one place, covering both MCP and the human-
        # facing endpoints, with zero changes needed to any tool
        # implementation. It only records, never rejects - capability
        # boundaries still belong to the surface gate
        import uvicorn
        _app = AUDIT.middleware(mcp.streamable_http_app())
        uvicorn.run(_app, host=_HOST, port=_PORT)
    else:
        mcp.run()                              # stdio: same-host / selftest
