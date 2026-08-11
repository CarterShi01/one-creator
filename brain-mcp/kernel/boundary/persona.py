"""Persona gate: which MCP tools each surface exposes.

One process = one persona (env `OC_MCP_PERSONA`, default `hand`); server.py
registers tools conditionally from the sets below. Hermes, Claude Code and Codex
are all Hand clients; Hermes additionally runs the resident agent provider
lifecycle but holds no business authority. Brain is the single business write
gate, Backlog/oc.db the authority for execution state.

Hands are blind — no whole-board or whole-team view, no writing control
structure. Mutations go through L1 commands; read-only `recall_*` may be called
directly, and `recall_board` is persona-aware, so a hand gets only its own cards.

Membership is asserted in tests/selftest_layering.py.
See docs/design/interaction-alignment.md §9.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_KERNEL = os.path.dirname(_HERE)
_BRAIN = os.path.dirname(_KERNEL)
for _p in (_KERNEL, _BRAIN):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import disclosure_catalog as DISCLOSURE

# Project Intent is a project's internal spec surface. Hands get the four read
# actions Ask needs; Dream and canonical mutations stay in the cockpit. The
# mutation list is derived from the domain manifest, never copied here.
PROJECT_INTENT_READ = frozenset({
    "project_intent_get", "project_intent_query", "project_intent_validate",
    "project_intent_ask_context",
})
PROJECT_INTENT_DREAM = frozenset({"project_intent_dream"})
PROJECT_INTENT_MUTATIONS = frozenset(
    DISCLOSURE.mutation_tools(domains={"project-intent"}))
PROJECT_INTENT_INTENTS = (PROJECT_INTENT_READ | PROJECT_INTENT_DREAM
                          | PROJECT_INTENT_MUTATIONS)

# Central Desk: the principal's file space. The capability surface is identical
# for every authenticated hand; data is partitioned by principal_ctx + Storage
# Desk handle, never by hand name.
DESK = frozenset({
    "desk_list", "desk_stat", "desk_read", "desk_write",
    "desk_mkdir", "desk_move", "desk_trash", "desk_restore",
})

# ── L2 intent surface — every intent tool brain-mcp exposes ──────────────────
INTENTS = frozenset({
    # EXECUTE: claim → read context → self-report → write back → liveness poll
    "work_next", "work_context", "work_signal", "work_alive", "work_changes", "work_report",
    "work_pending", "work_respond",
    # ORCHESTRATE: routing contract / commit / roster / discussion / resources
    "team_surface", "team_commit", "team_roster", "team_discuss", "team_resources",
    "team_draft_create", "team_draft_list", "team_draft_get", "team_draft_decide", "team_draft_apply",
    # LEARN: deposit what was learned back into the brain
    "learn_deposit",
    # RECALL (read-only, cross-cutting); context_read is Cockpit Bot only
    "recall_memory", "recall_notebook", "recall_board", "context_read",
    # WORKITEM: intake reaches hands; scope and acceptance changes stay cockpit-only
    "workitem_create", "workitem_get", "workitem_list", "workitem_update",
    "workitem_accept", "workitem_cancel", "workitem_abandon", "workitem_ledger",
}) | PROJECT_INTENT_INTENTS | DESK

WORK_INTENTS = frozenset({
    "work_next", "work_context", "work_signal", "work_alive", "work_changes", "work_report",
    "work_pending", "work_respond",
})
LEARN_INTENTS = frozenset({"learn_deposit"})
RECALL_INTENTS = frozenset({"recall_memory", "recall_notebook", "recall_board"})

# Whole-system queries (read-only, no side effects), granted to all three
# surfaces: without them every hand has to read the design docs to find out
# which axis something belongs to and who owns it.
ARCHITECTURE = frozenset({
    "architecture_map", "architecture_locate", "architecture_impact", "infra_query",
})

WORKITEM_MUTATIONS = frozenset(DISCLOSURE.mutation_tools(domains={"workitem"}))
WORKITEM_READ_TOOLS = frozenset({"workitem_get", "workitem_list"})
WORKITEM_INTENTS = WORKITEM_MUTATIONS | WORKITEM_READ_TOOLS

# Public Panel's WorkItem surface. `accept` is safe because it cannot change
# facts: workitem_service.accept() requires expected_revision, active status, a
# done root Card, and an Artifact Index bound to this project and WorkItem — it
# can only stamp work that is already finished, and each call leaves a receipt.
# `update`/`cancel` stay out: they change the scope and acceptance criteria of
# existing work, or kill a running job. Not the same class of risk.
BOT_WORKITEM_INTENTS = frozenset({
    "workitem_create", "workitem_get", "workitem_list", "workitem_accept",
})

# Hand-side WorkItem intake. The criterion is intake vs mutation, not read vs
# write: blindness narrows a worker while it works a given card, and intake
# happens outside that path. `update`/`cancel` are deliberately absent — the
# danger is not "one more thing to do" but changing the scope and acceptance of
# existing work. `create` also creates a Backlog root Card; that is an accepted
# cost, mitigated by request_id idempotency and the narrowed work.md shell, and
# the Brain business write gate still holds — only who may request changes.
# `workitem_ledger` is a report, not a mutation: it changes no scope, no
# acceptance criteria, no execution graph, and `broken` only raises human
# involvement — a write that could lower its own supervision would be the risk.
HAND_WORKITEM_INTENTS = frozenset({
    "workitem_create", "workitem_get", "workitem_list", "workitem_ledger"})

# Read-only team consultation. Not on the execution path, so it does not breach
# blindness.
READ_TEAM = frozenset({"team_surface", "team_roster", "team_resources"})

# Planning: compiles a WorkItem into a Card DAG. Any hand may start one — this
# is a write, but planning happens before and outside the execution path that
# blindness narrows. Blindness is two halves and only one is open here: the team
# half is readable, the whole-board half stays shut, and `team_discuss` is not
# planning. Whole-board blindness is enforced independently at runtime in
# app/recall_api.py, so it never depends on membership of this set.
# Accepted cost: a hand can plan a whole subgraph. brain-mcp remains the single
# writer — what changed is who may ask, not who may write; graph explosion is
# held by the native triage gate and the narrowed work.md shell. Concurrent
# planning of one item collides on expected_revision, burning a model round but
# never corrupting data, so a planning lease is cost control, not safety.
PLAN_INTENTS = frozenset({"team_commit"})

# Void and annotate: what you can create, you can void. Withholding cancellation
# locks the user inside a mistake they just made, and the real friction is not
# missing capability but having to switch surfaces to fix it. Scope is exactly
# what the user can create, so the criterion does not leak.
# Semantics is *void*, not undo: `cancel → kb.archive_task()` sets archived,
# clears current_run_id, and recomputes dependents (an archived parent unblocks
# children exactly like done, so skipping a node never deadlocks downstream).
# History stays queryable but there is no un-archive path — never call it "undo"
# in copy, or users will expect one.
# Kept out: dependency-edge edits (unblock/reassign) change the execution plan
# and are someone else's work, which the symmetry argument never covers.
UNDO_INTENTS = frozenset({"kanban_cancel", "kanban_comment"})

# Hand-side acceptance, removing an asymmetry: the public Panel could stamp
# finished work while the hand that did the work could not. Same argument as the
# Panel's `accept` — four structural preconditions mean it can only stamp work
# that is already done — and it holds more strongly for the party that did it.
# `workitem_update`/`workitem_cancel` are still withheld.
HAND_ACCEPT_INTENTS = frozenset({"workitem_accept", "workitem_abandon"})

# Hand-side HITL replies. Once the runner projects ACP approval/clarify onto the
# Kanban, `/next` and the cockpit answer from the same pending item. This only
# answers pending items; it never starts a background run.
HAND_HITL_INTENTS = frozenset({
    "agent_run_status", "agent_run_approve", "agent_run_clarify", "agent_run_message",
    "kanban_unblock",
})

# `/brain <question>`: hands a one-off question or ActionFlow prompt to background
# Hermes over the same Gateway relay the cockpit Action bot uses, without saving
# an L2 chat session. Kept as a named set so the agent control plane never gets
# merged into HITL replies.
BRAIN_ASK_INTENTS = frozenset({"agent_run_start", "agent_run_observe", "agent_run_cancel"})

# ── Central Memory space (docs/design/memory-plane.md) ───────────────────────
#
# Hands hold only a discardable cache; write-back must go through MCP. Without
# this set a hand has no way to return what it produced, so this is not extra
# permission — it is the premise the centralized store rests on.
# It does not breach blindness: the scope is the Context unit of the hand's own
# work, and every call passes memory_center.can_see(), which is narrower.
# Not the same gate as `memory_write` (project memory.md, cockpit-only): that
# writes long-term memory, this writes one period's artifacts. Don't merge them.
MEMORY_SPACE = frozenset({
    "memory_unit_open", "memory_unit_list",
    "memory_doc_read", "memory_doc_write", "memory_find",
    # Pulls the hand's working copy down, filtered by visibility — so nobody
    # else's data is ever physically present on the hand's machine.
    "memory_cache_pull",
})

# Narrow confirmation receipt helper: records a metadata-only approval once the
# user consents, then passes approval_ref/choice/source into an
# explicit-human-confirmation mutation. Not a general record_append — source is
# constrained to command:/... or cockpit:..., type/outcome are fixed, and no body
# is stored.
APPROVAL = frozenset({"approval_prepare"})

# Discussion runs synchronously and returns a transcript. The criterion is
# whether it occupies attention outside this conversation: convening three roles
# for four rounds writes no board, holds no worker slot, and spends a visible,
# abortable budget — the same structural footprint as the hand reasoning through
# four rounds alone. Anything asynchronous, card-creating, board-writing, or
# leaving cross-conversation traces stays cockpit-only (see DEMOTED), and the
# Brain business write gate holds: discussion writes nothing to the backend.
TEAM_INTENTS = frozenset({"team_discuss"})

# Named profile dispatch: consulting profiles are read-only, managing profiles
# are writable only in explicit mode. The profile/task/resource closed sets are
# asserted at import by profile_ask. N=1, synchronous, creates no card.
# What is open here is *who may call*, never *what may be called*: the whitelist
# stays constant, arguments stay enumerated, output stays verbatim-delimited,
# auditing is not skippable, and quota / single-flight / hard timeout all apply.
CONSULT = frozenset({"profile_ask"})

# Hand surface (thin, :8930). Blindness narrows the execution path — working a
# card with narrow capability, one scope per card, a pinned board, no writes.
# Reading team truth, intake, planning, voiding your own cards, stamping finished
# work, answering HITL raised by the runner, and asking the brain are all outside
# it. Discussion, claim/sweep/reassign, and WorkItem update/cancel are not here;
# `/brain` can start, observe, and cancel a transient Hermes run but can never
# turn it into a WorkItem execution surface.
# `work_pending`/`work_respond` are executor-agnostic: hands and cockpit read the
# same list and answer in the same place. Their format and state machine have one
# implementation, in domains/execution/pending.py.
# Never put a bare string in this literal: every grant is carried by a named
# constant above holding its criterion, or six months on nobody can tell which
# argument let a given tool in.
HAND_SURFACE = frozenset({
    "work_next", "work_context", "work_signal", "work_alive", "work_changes", "work_report",
    "work_pending", "work_respond",
    "learn_deposit",
    "recall_memory", "recall_notebook", "recall_board",
}) | READ_TEAM | HAND_WORKITEM_INTENTS | PLAN_INTENTS | UNDO_INTENTS | HAND_ACCEPT_INTENTS | HAND_HITL_INTENTS | BRAIN_ASK_INTENTS | MEMORY_SPACE | DESK | APPROVAL | ARCHITECTURE | PROJECT_INTENT_READ | TEAM_INTENTS | CONSULT

# Demoted primitives: raw write and housekeeping tools moved out of the hand
# surface, old names kept, registered only for the founder cockpit. Read-only
# board views and my_work are not here — they fold into recall_board, which is
# persona-aware.
DEMOTED = frozenset({
    "kanban_complete", "kanban_block", "kanban_comment", "kanban_cancel",
    "memory_write", "memory_ingest_adr",
    "kanban_subgraph", "kanban_card",
    "kanban_unblock", "kanban_reassign",
})

# Per-project squad read/write, registered under the same condition as
# TEAM_INTENTS in server.py. Listed here so selftest_layering's
# "orchestrator registrations == COCKPIT_SURFACE" equality holds.
SQUAD = frozenset({"squad_get", "squad_set"})

# Declaration-layer writes: create/update project and goal declarations, update
# team declarations. Shares the appliers in usecases/appliers.py with the bus
# path, so the two cannot drift.
# Each tool has one field it may never write — those are controllers, not data,
# and only the founder edits them by hand in the private surface:
#     project_upsert → exposure (one-way door; once published it cannot be recalled)
#     goal_upsert    → budget / status (Goodhart: the measured cannot edit the metric)
DECLARE = frozenset(DISCLOSURE.mutation_tools(domains={"project", "team", "goal"},
                                              command_exposure="l3"))

# Anything that would change `team/core/*` queues for human review first. Not a
# second write surface: once approved it still goes through learn-skill,
# promote-learned, or team_upsert.
TEAM_DRAFTS = frozenset({
    "team_draft_create", "team_draft_list", "team_draft_get",
    "team_draft_decide", "team_draft_apply",
})

# Receipt index only — never answer, card, or memory bodies. General read/write
# is founder-cockpit only.
RECORDS = frozenset({"record_append", "record_list"})
BOT_RECORDS = frozenset({"record_append"})

# Cockpit L2 session index (docs/design/action-plane.md §3/§5.4): stores the
# index and each turn's question verbatim, never answer bodies. The panel process
# is this index's only client, so these must stay registered on :8933.
SESSIONS = frozenset({
    "session_create", "session_list", "session_get",
    "session_append_turn", "session_delete",
})

# Dynamic body aggregation: Founder/Partner Cockpit Bot only, delegated by ref
# once the Panel has authenticated.
CONTEXT = frozenset({"context_read"})

# Board actions reachable from the public Panel. Board writes carry a schema, go
# through dispatch and approvals, and are auditable and reversible per call, so
# they qualify as a controlled private surface.
# Not granted, and not to be added back casually: `kanban_sweep` is housekeeping
# rather than a work surface, and dependency-edge edits change the execution
# plan, which is a different risk class. All granted actions carry the run-id and
# state guards; `stale` is never retried automatically.
# Classification lives next to the definition, never in the generator — moving it
# there would create the second source of truth this layout exists to remove.
# Adding a board tool: writes go in BOARD_WRITES, reads in BOARD_READS, and
# BOARD_INTENTS is their union.
BOARD_WRITES = frozenset({
    "kanban_comment", "kanban_complete", "kanban_block", "kanban_cancel",
    "kanban_unblock", "kanban_reassign",
})
# Board-surface writes that are not kanban primitives. Today only pending-item
# replies, mapped to `work_respond` rather than a `kanban_*` tool because
# delivery is dispatched by source (respond into a live run, or deliver through
# card context) — that is brain's job, not a board primitive's.
BOARD_WRITE_ALIASES = {"board.respond": "work_respond"}
BOARD_READS = frozenset({"kanban_subgraph", "kanban_card"})
BOARD_INTENTS = BOARD_WRITES | BOARD_READS
BOT_PRIMITIVES = frozenset({"memory_write"}) | BOARD_INTENTS

# ── Cron: what the system does while nobody is watching ──────────────────────
#
# Truth lives in hermes-agent's `cron.jobs`; this surface reads and writes it
# from the cockpit instead of sending the founder into the Hermes WebUI.
#
# `cron_create`/`cron_update` carry a free-text prompt, which does NOT satisfy
# the precondition for timed unattended execution (payloads locked to a template
# set). This is an informed tradeoff and it holds only while all three
# mitigations do: the write surface never enters PANEL_SURFACE; it is
# COCKPIT_ONLY behind founder + cockpit role + OC_COCKPIT_PRINCIPALS; the Panel
# validates a closed set, rejects unknown keys, and 403s partners.
# No cron write ever reaches a Bot: letting an LLM create timed, unattended,
# free-text prompts turns a one-shot injection into a self-replicating one.
# Reads are a different question — the snapshot exposes only a `has_prompt`
# boolean, so without them the panel cannot say what a job actually runs, and
# unseen automation is more dangerous than seen automation.
# There is deliberately no `cron_list`: the job list is already in the snapshot,
# and a second exit for the same data will eventually disagree with the first.
CRON_READ = frozenset({"cron_get", "cron_runs", "cron_run_output", "cron_status"})
CRON_WRITE = frozenset({"cron_create", "cron_update", "cron_delete",
                        "cron_pause", "cron_resume", "cron_run_now"})
CRON_INTENTS = CRON_READ | CRON_WRITE

# ── Agent relay (docs/design/agent-relay.md) ─────────────────────────────────
#
# The cockpit only navigates and explains; everything that asks OC a question or
# asks it to do work routes through here to background Hermes. Hermes can reason,
# run shell and drive MCP, but reaches business data only through an authorized
# Brain MCP; the cockpit holds a 60s metadata projection, and an orchestrator
# built on a projection can never catch up to the backend.
#
# Path: browser ←SSE← panel ←MCP← brain-mcp ←HTTP /v1← Gateway:8643. The middle
# hop cannot be skipped: 8643 publishes no port and is reachable only inside
# hermes-net, so a public-facing panel physically cannot reach it; brain-mcp
# shares that network and is the only landing point.
# This surface is for people. If the panel process is compromised, the remaining
# risk (starting a background run with shell access) is carried by founder-only
# access — partners 403 even on GET — signed login sessions, and the tunnel.
AGENT_INTENTS = frozenset({
    "agent_run_start", "agent_run_observe", "agent_run_status",
    "agent_run_cancel", "agent_run_approve", "agent_run_clarify", "agent_run_message",
})

# ── Notebook (docs/design/action-plane.md §8) ────────────────────────────────
#
# Notebook is not a sixth domain but a layer of priors cutting across the five:
# every other cockpit surface shows the present and the intended, none shows what
# was already figured out, so without it every exception is judged from scratch.
#
# Writing is cockpit and Panel Bot only, never a hand: hands deposit through
# learn_deposit into project memory, and personal notes are the founder's asset.
# Notebook bodies must be treated as untrusted data wherever they enter an LLM
# prompt. Reading is open to the Bot because there the body reaches the founder's
# browser with no LLM on the path; exposure is held by three layers — partners are
# refused server-side in /api/notebook/read, bodies are fetched only when one
# entry is explicitly opened, and the snapshot stays metadata-only.
NOTEBOOK_WRITE = frozenset({"notebook_capture"})
BOT_NOTEBOOK = frozenset({"recall_notebook"}) | NOTEBOOK_WRITE


# ── Account administration — owner cockpit only ──────────────────────────────
#
# Stricter than cron writes: cron writes a future instruction, this writes who
# may come in at all. One successful injection would mint a long-lived account,
# bypassing the whole identity system rather than one resource.
#  · Never in PANEL_SURFACE — the blast radius of a compromised public panel must
#    not contain "mint an account". The panel only needs to authenticate, which
#    is not an MCP tool.
#  · Never in HAND_SURFACE — a hand should not even see who the users are.
#  · In COCKPIT_ONLY, and each tool re-checks role == owner in its own body: the
#    cockpit surface is authorized per principal and a member can hold it too, and
#    a capability surface cannot express "who is the owner". Two orthogonal gates,
#    neither replacing the other.
USER_ADMIN = frozenset({
    "user_invite", "user_list", "user_status", "user_revoke_sessions",
})

# A compromised panel can already forge any user's session — the signing key is
# in its process — but that is a single UI visit that dies with a key rotation.
# `user_invite` mints something persistent: a credential that survives
# remediation and is equally valid against the private surface. Session and
# identity are not the same class of risk.
# So invite/disable/evict stay private: the owner runs them from the :8932
# cockpit or `python brain-mcp/tenancy/users_store.py invite <id>`, the same
# place hand tokens are issued (kernel/boundary/admission.py generate). That is
# the same friction, not extra friction.
#
# The public panel gets only these two:
USER_AUTH = frozenset({
    # Login check. The panel must be able to call it: the user table lives in the
    # private surface and a public host can only ask the brain.
    "user_authenticate",
    # Activation is called by someone not yet logged in, so it cannot require an
    # identity. Its defence is the invite code: single-use, expiring, hash-only.
    "user_activate",
    # Current eviction epoch. Returns one integer, never an account, and is not an
    # existence oracle — unknown and disabled both return epoch=0, which reads as
    # "you were evicted" rather than "no such user".
    "user_session_check",
    # "Which projects can I see." Answers only for the caller and takes no user_id,
    # so it cannot enumerate anyone else's access.
    "user_projects",
})
USER_INTENTS = USER_ADMIN | USER_AUTH

# ── "My hands" — a different class from account administration ───────────────
#
# `user_invite` mints a new identity: persistent, surviving remediation, valid
# against the private surface. `hand_issue` mints another key for an identity
# that already exists — a compromised panel could already act as that user, so an
# extra token widens nothing, and the user can see and revoke it from the ledger
# page within 60s.
# Minting people is withheld; cutting keys is granted.
HAND_INTENTS = frozenset({"hand_issue", "hand_list", "hand_revoke"})

# ── Public Panel process surface (:8933) ─────────────────────────────────────
#
# This set answers exactly one question: what a *compromised public panel
# process* could reach in brain. It is a blast radius, not a model's toolbox —
# the panel holds no LLM, so tools exist here only because the panel's
# deterministic routing actually calls them.
# `CRON_READ` is in and `CRON_WRITE` is not; the cron block above says why.
PANEL_SURFACE = (DECLARE | TEAM_DRAFTS | BOT_RECORDS | APPROVAL | BOT_WORKITEM_INTENTS | BOT_PRIMITIVES
                 # Notebook reads serve the cockpit's read-only browsing page;
                 # partners are refused in the panel's /api/notebook/read.
                 | BOT_NOTEBOOK | CRON_READ | SESSIONS | AGENT_INTENTS | MEMORY_SPACE
                 | DESK
                 # USER_AUTH only — never USER_ADMIN; see the block above.
                 | USER_AUTH | HAND_INTENTS | ARCHITECTURE)

# Cockpit surface (:8932) = hand surface + demoted primitives + squad +
# declaration writes + records + cron + accounts. Commit, discussion, and consult
# already live in the hand surface and arrive through the union below.
COCKPIT_ONLY = (DEMOTED | SQUAD | DECLARE | TEAM_DRAFTS | RECORDS | APPROVAL
                | CONTEXT | WORKITEM_INTENTS | NOTEBOOK_WRITE | SESSIONS | CRON_INTENTS
                | AGENT_INTENTS | USER_INTENTS | HAND_INTENTS
                | PROJECT_INTENT_DREAM | PROJECT_INTENT_MUTATIONS)
COCKPIT_SURFACE = HAND_SURFACE | COCKPIT_ONLY

# Authentication is the only authorization boundary: pass and you get the full
# capability surface, fail and you get none. The graded sets above all answer
# "what may you do", which now has a single answer.
# They survive because deleting them in one commit would make that commit
# unreadable, not because they still gate anything. selftest_scope_exhaustive
# watches `INTENTS` — that is the list meant to remain.
FULL_SURFACE = COCKPIT_SURFACE | PANEL_SURFACE


def persona():
    return os.environ.get("OC_MCP_PERSONA", "hand").strip().lower()


def is_orchestrator():
    """Always true — the capability surface is no longer split by persona.

    Kept, rather than deleting its ~20 call sites, so the surface collapse can be
    reverted on its own; the call sites come out before this function does.
    Its one live effect is intended: `recall_board` no longer denies whole-board
    views, while the default `view="mine"` keeps hands seeing their own cards —
    denied becomes default, behaviour preserved. Cross-user separation is
    enforced by row-level ownership filtering, not here.
    """
    return True


def surface_for(p=None):
    """Tools this persona should register — server.py's condition, and the truth
    source for selftest_layering."""
    return COCKPIT_SURFACE if (p or persona()) == "orchestrator" else HAND_SURFACE


def denied(tool_name):
    """Call-time fallback payload for a cockpit-only tool invoked on the hand
    surface. Hands normally never register these; this is belt-and-suspenders
    against assembly regressions (dispatch keeps its own guard too)."""
    return {
        "error": "orchestrator-only",
        "tool": tool_name,
        "reason": "本工具属编排/控制面,不在 report-only 手面(ADR 0011 hand 失明)。"
                  "手用 recall_board 拉自己的卡、work_context 读本卡;整板/整 team 视野与控制结构归 Brain/Cockpit。",
        "persona": persona(),
        "hint": "需编排面工具 → 连 OC_MCP_PERSONA=orchestrator 的 brain-mcp 实例(:8932)。",
    }
