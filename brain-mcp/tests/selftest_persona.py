#!/usr/bin/env python3
"""Offline selftest for the persona gate (hand-surface blindness) plus the
three-tier surface sets.
No MCP/network. Deep structural/registration invariants live in a
separate selftest; this one only verifies the persona mechanism and the
relationships between surface sets."""
import importlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # tests/ up to the brain-mcp root, so _paths resolves
import _paths  # noqa: F401,E402  (adds subdirectories to sys.path)
import disclosure_catalog  # noqa: E402
results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def reload_persona():
    import persona
    return importlib.reload(persona)


def main():
    # default (unset) = hand
    os.environ.pop("OC_MCP_PERSONA", None)
    P = reload_persona()
    # persona() still answers honestly what this process's own environment
    # declares (deployment information, still useful), but
    # is_orchestrator() is always true now — capability is no longer split
    # by persona. The original assertion ("default hand implies not
    # orchestrator") guarded that split, and the split has since been
    # replaced: cross-user isolation now lives in ownership row-level
    # filtering (guarded exhaustively); unauthenticated access is blocked
    # by the authentication gate itself
    check("persona() 仍如实报 env(部署信息不丢)", P.persona() == "hand")
    check("★ ADR 0091:is_orchestrator 恒真 —— 能力面不再二分(隔离已搬去 scope.py)",
          P.is_orchestrator())
    d = P.denied("team_commit")
    check("denied 形状(error/tool/persona/hint)",
          d.get("error") == "orchestrator-only" and d.get("tool") == "team_commit"
          and d.get("persona") == "hand" and "orchestrator" in d.get("hint", ""))

    # orchestrator opt-in
    os.environ["OC_MCP_PERSONA"] = "orchestrator"
    P = reload_persona()
    check("OC_MCP_PERSONA=orchestrator → is_orchestrator", P.is_orchestrator())
    os.environ["OC_MCP_PERSONA"] = "hand"
    P = reload_persona()
    check("显式 hand:persona() 照报,is_orchestrator 仍恒真(同上)",
          P.persona() == "hand" and P.is_orchestrator())

    # surface sets — the source of truth for the three-tier cut
    INT, HAND, COCK = set(P.INTENTS), set(P.HAND_SURFACE), set(P.COCKPIT_SURFACE)
    TEAM, DEM = set(P.TEAM_INTENTS), set(P.DEMOTED)
    SQUAD, DECLARE = set(P.SQUAD), set(P.DECLARE)
    CONSULT, RECORDS, CONTEXT = set(P.CONSULT), set(P.RECORDS), set(P.CONTEXT)
    APPROVAL = set(P.APPROVAL)
    NOTEBOOK_W = set(P.NOTEBOOK_WRITE)
    SESSIONS = set(P.SESSIONS)
    CRON = set(P.CRON_INTENTS)
    AGENT = set(P.AGENT_INTENTS)
    TEAM_DRAFTS = set(P.TEAM_DRAFTS)
    USER_ADMIN = set(P.USER_ADMIN)
    USER_AUTH = set(P.USER_AUTH)
    HANDS = set(P.HAND_INTENTS)
    BOT = set(P.PANEL_SURFACE)
    PROJECT_READ = set(P.PROJECT_INTENT_READ)
    PROJECT_DREAM = set(P.PROJECT_INTENT_DREAM)
    PROJECT_MUTATIONS = set(P.PROJECT_INTENT_MUTATIONS)
    PROJECT_INTENT = set(P.PROJECT_INTENT_INTENTS)
    DESK = set(P.DESK)

    WORKITEM = set(P.WORKITEM_INTENTS)
    HAND_WI = set(P.HAND_WORKITEM_INTENTS)
    PLAN = set(P.PLAN_INTENTS)
    UNDO = set(P.UNDO_INTENTS)
    HAND_ACCEPT = set(P.HAND_ACCEPT_INTENTS)
    HAND_HITL = set(P.HAND_HITL_INTENTS)
    BRAIN_ASK = set(P.BRAIN_ASK_INTENTS)
    # the count grew from 23 to 25 with work_pending/work_respond, the read
    # and answer endpoints for pending items. These are not another set of
    # HITL tools, they consolidate an existing one into a single place —
    # the format used to live in a runner's private module with the state
    # machine only encoded in prompt text, zero implementation on the
    # cockpit side, breaking the rule of one source of truth with two
    # trigger points.
    # then 25 to 30 with team_draft_* (the latest human-curation queue).
    # The same day, the remote agent-relay opened three BRAIN_ASK tools,
    # bringing the hand surface to 31.
    # then 30 to 31 with workitem_ledger, a concerns ledger — a report,
    # not a change (it never touches scope/acceptance/execution graph),
    # and a broken state only ever increases human involvement, so it
    # belongs on the hand surface
    check("INTENTS = 51(43 + Central Desk 八件)",
          len(INT) == 51 and PROJECT_INTENT <= INT and DESK <= INT, str(sorted(INT)))
    check("DECLARE 从 capability catalog 的 command-visible mutation tools 派生",
          DECLARE == set(disclosure_catalog.mutation_tools(
              domains={"team", "project", "goal"}, command_exposure="l3")),
          str(sorted(DECLARE)))
    check("WORKITEM mutation tools 从 capability catalog 派生",
          set(P.WORKITEM_MUTATIONS) == set(disclosure_catalog.mutation_tools(
              domains={"workitem"})),
          str(sorted(P.WORKITEM_MUTATIONS)))
    # then 32 to 37 with the central memory space. The criterion is not
    # "grant a bit more access," it's the precondition the storage model
    # itself depends on: the hand side has only discardable cache, and
    # without this group a hand has no way at all to send its output back
    # to the center. The scope is its own work item's context unit, and
    # every call passes a project-membership visibility check — narrower
    # than blindness, not wider.
    # then +3 for read-only, zero-side-effect architecture queries. Reason
    # for the hand surface: a hand needs to know which axis this belongs
    # to and who owns it before deciding a next step; without it, every
    # hand would have to read dozens of design documents on its own.
    # then +2 for team_discuss/profile_ask. The criterion isn't "loosen a
    # bit more," it's that the shape of discussion itself changed — once
    # it moved from asynchronously opening a card to synchronously
    # returning a summary, the criterion of "does this consume attention
    # outside this conversation" no longer points at it. Neither writes a
    # board, occupies a worker, or spends budget outside a person's view,
    # and both are interruptible
    check("HAND_SURFACE = 57(49 + Central Desk 八件)", len(HAND) == 57, str(len(HAND)))
    check("HAND_SURFACE 恰好 = 既有手面 + Project Intent 只读四件 + 议事/咨询 + Desk",
          HAND == {"work_next", "work_context", "work_signal", "work_alive", "work_changes", "work_report",
                   "work_pending", "work_respond",
                   "learn_deposit", "recall_memory", "recall_notebook", "recall_board",
                   "team_surface", "team_roster", "team_resources",
                   "workitem_create", "workitem_get", "workitem_list", "workitem_ledger",
                   "team_commit",
                   "kanban_cancel", "kanban_comment", "workitem_accept", "workitem_abandon",
                   "agent_run_status", "agent_run_approve", "agent_run_clarify", "agent_run_message",
                   "agent_run_start", "agent_run_observe", "agent_run_cancel",
                   "kanban_unblock",
                   "memory_unit_open", "memory_unit_list",
                   "memory_doc_read", "memory_doc_write", "memory_find",
                   "memory_cache_pull",
                   "approval_prepare",
                   "architecture_map", "architecture_locate", "architecture_impact", "infra_query",
                   "project_intent_get", "project_intent_query", "project_intent_validate",
                   "project_intent_ask_context",
                   "team_discuss", "profile_ask",
                   "desk_list", "desk_stat", "desk_read", "desk_write",
                   "desk_mkdir", "desk_move", "desk_trash", "desk_restore"},
          str(sorted(HAND)))
    check("Project Intent 分面:读四件给手；Dream 与 canonical mutation 只给座舱",
          PROJECT_READ <= HAND and PROJECT_READ <= COCK
          and (PROJECT_DREAM | PROJECT_MUTATIONS).isdisjoint(HAND)
          and PROJECT_INTENT <= COCK and PROJECT_INTENT.isdisjoint(BOT),
          str(sorted(PROJECT_INTENT & HAND)))
    check("context_read 只在 Cockpit surface", CONTEXT == {"context_read"} and CONTEXT.isdisjoint(HAND))
    # a later revision, growing this set further, changed what it means
    # entirely — from "what can this turn's model in the panel call at
    # most" to "what can a compromised panel process call." Seven agent-
    # intent and five session tools were being called by the panel all
    # along yet had never been on this surface, so the server's own
    # registration gate never held true and those tools were never
    # registered at all — sessions and the relay were both dead on
    # arrival. Three tools were removed — they existed only to feed an
    # LLM's function manifest, and the panel's deterministic routing never
    # called any of them, only expanding the blast radius for nothing. The
    # negative set remains this assertion's real weight — it pins down
    # what was never released, not just an updated count.
    #
    # three tools were added for user authentication (authenticate,
    # activate, session check) — exactly these three: login must ask the
    # private side, since the user table lives there and the public
    # machine can't read it; activation by definition can't require
    # identity; and the kick criterion returns only an integer. User
    # administration (opening/disabling/kicking accounts) is deliberately
    # excluded — a compromised panel forging a session is a containable
    # incident, but it must never be able to open an account (persistent,
    # and just as effective against the private side). A negative
    # assertion below pins this down.
    #
    # three tools were added for a hand's own machine (issue/list/revoke)
    # — a different tier from account administration: the latter creates a
    # person (a new, persistent identity reaching the private surface),
    # this one issues a key (another key for an existing identity, never
    # expanding a compromised panel's existing access, and visible and
    # revocable by the user themselves).
    #
    # recall_notebook was added — the cockpit's read-only browsing page
    # needs the body, and since the cockpit UI is served by the panel
    # process, not expanding this surface would leave the page unable to
    # read it. This is the first time a read tool entered the bot surface.
    # An earlier concern about the LLM-consumption path still holds; what
    # this allows is "body into a person's browser," a path with no LLM
    # involved, backstopped by a hard rejection for non-founders on the
    # panel side plus the snapshot staying metadata-only (the body is
    # fetched on demand, once).
    #
    # team_draft_* was added — the latest human-curation queue that the
    # panel/cockpit must be able to view, approve, and apply; it writes
    # shared team-as-code candidates, not runtime-private data.
    #
    # the central memory space's five tools were added — the cockpit needs
    # to read and search the central memory body (the run page's context
    # surface), and the panel is its serving process. Different from a
    # separate cross-source aggregation read tool, which stays off this
    # surface entirely: these five are scoped to a single memory space and
    # each pass a project-membership check individually.
    #
    # focus_update was added deliberately, not by drift — the focus
    # declaration used to be hand-edited only, and this is its first
    # programmatic landing point. It only became visible after
    # regenerating derived artifacts: this assertion reads a generated
    # catalog, and a stale catalog hides a new mutation — someone adding a
    # surface entry won't hit this gate, only someone who runs the global
    # generator will
    check("PANEL_SURFACE 恰好 68(既有 60 + Central Desk 八件)",
            len(BOT) == 68 and DESK <= BOT
            and "recall_notebook" in BOT
            and TEAM_DRAFTS <= BOT
            and {"memory_write", "record_append",
                  "approval_prepare",
                  "team_draft_create", "team_draft_list", "team_draft_get",
                  "team_draft_decide", "team_draft_apply",
                  "workitem_create", "workitem_get", "workitem_list", "workitem_accept",
                  "kanban_comment", "kanban_complete", "kanban_block", "kanban_cancel",
                  "kanban_unblock", "kanban_reassign",
                  "kanban_subgraph", "kanban_card",
                  "cron_get", "cron_runs", "cron_run_output", "cron_status",
                  "notebook_capture"} <= BOT
                and not BOT & {"work_next", "record_list", "kanban_sweep", "kanban_claim",
                               "workitem_update", "workitem_cancel",
                               # these two were carved out — leftovers from the
                               # pure-LLM era. There were originally three;
                               # recall_notebook was carved back in since the
                               # cockpit's read-only browsing page needs to read
                               # the body — it's in the positive assertion above
                               # now. context_read stays forbidden: it's a
                               # cross-source body-aggregation read, a different
                               # exposure tier from "read one named note," and
                               # must not be casually opened alongside it
                               "profile_ask", "context_read",
                               "cron_create", "cron_update", "cron_delete",
                               "cron_pause", "cron_resume", "cron_run_now"},
            str(sorted(BOT)))
    # a positive assertion — one that should have existed from the start;
    # its absence is exactly what let the relay-tools-never-registered bug
    # survive. The server decides registration by intersecting the intent
    # set with the surface: absent from the surface means silently
    # unregistered, and the panel only discovers tool-not-found at call
    # time. This must be asserted from the surface side
    check("中继七件必须在 PANEL_SURFACE 里(否则 panel→brain 那一跳结构上跑不通)",
          AGENT <= BOT, str(sorted(AGENT - BOT)))
    check("会话五件必须在 PANEL_SURFACE 里(panel 是会话索引的唯一客户端)",
          SESSIONS <= BOT, str(sorted(SESSIONS - BOT)))
    check("team draft 五件必须在 PANEL_SURFACE 里(`/learn` 候选/晋级队列)",
          set(P.TEAM_DRAFTS) <= BOT, str(sorted(set(P.TEAM_DRAFTS) - BOT)))
    # the hand surface now splits by intake versus change, no longer "zero
    # WorkItem tools for a hand." The old blanket-disjoint assertion is
    # retired — but never removed without a replacement: the assertion
    # below is the new blindness redline, and without it, anyone could
    # casually add accept/cancel to the hand surface with nothing to stop them.
    #
    # the bot side widened from create-only to create/get/list/accept —
    # being able to create work but never see, list, or accept it was a
    # functional limitation, not a security boundary. The hand surface
    # itself is untouched (the blindness redline is unaffected); the bot's
    # update/cancel are still not released.
    #
    # workitem_accept entered the hand surface. The old assertion that
    # neither update, accept, nor cancel intersected the hand set is
    # retired — never removed without a replacement, split instead into
    # "accept is present" plus "update/cancel are still absent." The
    # criterion: the public panel having accept while the local hand
    # didn't was an unjustified asymmetry; accept's four structural
    # preconditions (revision/active/root-card-must-be-done/artifact-
    # index ownership) mean it can only stamp work that's already
    # finished, which holds for the hand surface too, if anything even more so
    check("WorkItem:手面 = intake 三件 + accept;update/cancel 永不进手面;"
          "Bot 得建/读/验收但无 update/cancel",
          HAND_WI == {"workitem_create", "workitem_get", "workitem_list", "workitem_ledger"}
          and HAND_ACCEPT == {"workitem_accept", "workitem_abandon"}
          and (WORKITEM & HAND) == (HAND_WI | HAND_ACCEPT)
          and not (HAND & {"workitem_update", "workitem_cancel"})
          and (BOT & WORKITEM) == {"workitem_create", "workitem_get",
                                   "workitem_list", "workitem_accept"}
          and not (BOT & {"workitem_update", "workitem_cancel"}),
          str(sorted(WORKITEM & HAND)))
    # a single old assertion that used to guard three things at once —
    # team's shape and its disjointness from the hand set — is retired
    # once team_commit entered the hand surface, and never removed without
    # a replacement: all three things it guarded need their own assertion now.
    #
    # team_commit in HAND is a positive assertion. Without it, anyone
    # could pull planning back off the hand surface with nothing to stop
    # them, and the consequence would be silent: absent from the surface
    # means the server's registration gate never holds, the tool never
    # appears on the wire, and only a call-time tool-not-found reveals it
    # — the exact shape of an earlier real bug.
    #
    # team_discuss in HAND was flipped from a negative to a positive
    # assertion. The original reasoning was that planning opened but
    # discussion didn't, and without a negative assertion, the next person
    # to broaden the hand surface with the team intent set would casually
    # open discussion along with it. That guard was correct when written
    # and is now invalidated by the criterion itself: discussion moved
    # from asynchronously opening a card to synchronously returning a
    # summary, and the new criterion (does this consume attention outside
    # this conversation) no longer points at it. Flipping it to positive
    # doesn't remove the guard, it points the same guard the other
    # direction: without it, anyone could pull discussion back into the
    # cockpit with nothing to stop them, and a query surface would
    # silently lose its convening tier.
    #
    # the demoted-set-disjoint-from-hand assertion is the second half of
    # blindness, still closed. An assertion with the same name already
    # existed below it; it's explicitly merged in here, pinning "planning
    # opened, no other write primitive followed" as one readable whole
    check("① 规划进手面:team_commit ∈ HAND(ADR 0089 第五根正交轴)",
          PLAN == {"team_commit"} and PLAN <= HAND, str(sorted(PLAN - HAND)))
    check("② 议事进手面:team_discuss ∈ HAND(ADR 0111 同步化;它是 /ask 视角维的召集档)",
          TEAM == {"team_discuss"} and TEAM <= HAND and TEAM <= COCK,
          str(sorted(TEAM - HAND)))
    check("② ' 咨询进手面:profile_ask ∈ HAND(同判据:N=1 同步不建卡)",
          P.CONSULT == {"profile_ask"} and P.CONSULT <= HAND,
          str(sorted(P.CONSULT - HAND)))
    check("③ DEMOTED ∩ HAND == 作废/留痕 + HITL 解阻(失明第二半只开这些具名口)",
          (DEM & HAND) == (UNDO | {"kanban_unblock"}) and UNDO == {"kanban_cancel", "kanban_comment"},
          str(sorted(DEM & HAND)))
    # two old assertions — the demoted set disjoint from hand, and the
    # hand surface a subset of intents — are both retired at once: the
    # hand surface has primitives on it for the first time, not just
    # intents. Never removed without a replacement, so three things are
    # added: the primitives that leaked onto the hand surface are exactly
    # the undo set (one more or one fewer both fail); every other demoted
    # primitive is still entirely excluded (claim/sweep/complete/block/
    # editing dependency edges/writing memory, etc.); and the criterion
    # itself is assertable — what opened is undo, not graph editing.
    #
    # the non-intent set gained the central memory space, the same nature
    # as the earlier groups — a judged exception: the memory space's five
    # tools are the precondition of the hand-side-stays-stateless storage
    # model, not a casual widening.
    #
    # the non-intent set gained the consult tool, same nature — a judged
    # exception: it's a single-turn, synchronous, no-card consultation,
    # which by the new criterion doesn't belong exclusively to the cockpit
    check("ⓐ 手面里的非意图工具**恰好**是作废/留痕 + HITL 回复/解阻 + `/brain` 后台问答 + 中心 Memory + approval_prepare + architecture + 咨询(都是判过的例外,不是漂移)",
          (HAND - INT) == (UNDO | HAND_HITL | BRAIN_ASK | P.MEMORY_SPACE | APPROVAL
                           | P.ARCHITECTURE | P.CONSULT),
          str(sorted(HAND - INT)))
    check("ⓑ 其余降级原语仍全在手面之外(claim/sweep/complete/block/改图/写记忆)",
          (DEM - UNDO - {"kanban_unblock"}).isdisjoint(HAND),
          str(sorted((DEM - UNDO - {"kanban_unblock"}) & HAND)))
    # these three tools are themselves already retired, and remaining in
    # this negative set is deliberate: the criterion still holds, and the
    # gate has downgraded from "never let it in" to "never let it come back"
    check("ⓒ HITL 只开 unblock,不开 claim/sweep/reassign/priority/complete/block",
          "kanban_unblock" in HAND
          and not (HAND & {"kanban_claim", "kanban_sweep",
                           "kanban_reassign", "kanban_priority", "kanban_complete", "kanban_block"}),
          str(sorted(HAND & {"kanban_claim", "kanban_sweep", "kanban_unblock",
                             "kanban_reassign", "kanban_priority"})))
    check("只读团队咨询(surface/roster/resources)在手面(ADR 0041)",
          {"team_surface", "team_roster", "team_resources"} <= HAND)
    # the note-writing surface: personal notes are the founder's own
    # asset — a hand's own output writes to project memory through a
    # separate deposit path, never directly to the notebook. The read
    # surface a hand has always had is unchanged
    check("notebook 写面 cockpit/Bot only;手面只读不写",
          NOTEBOOK_W == {"notebook_capture"} and NOTEBOOK_W.isdisjoint(HAND)
          and "recall_notebook" in HAND and NOTEBOOK_W <= BOT)
    check("COCKPIT_SURFACE = HAND + 全部 cockpit capability",
          COCK == HAND | TEAM | DEM | SQUAD | DECLARE | CONSULT | RECORDS | CONTEXT | WORKITEM
                  | APPROVAL | NOTEBOOK_W | SESSIONS | CRON | AGENT | USER_ADMIN | USER_AUTH
                  | HANDS | TEAM_DRAFTS | PROJECT_DREAM | PROJECT_MUTATIONS)
    # the account surface's two boundaries. The criterion matches the cron
    # write surface's, and is stricter: cron writes "an instruction to run
    # in the future," an account writes "who can get in in the future" —
    # one injection could open a standing account for itself, bypassing
    # the entire identity system rather than one resource
    check("① 开户面(USER_ADMIN)一件都不进公网 panel 面 —— 那是持久化,不是会话",
          USER_ADMIN.isdisjoint(BOT), sorted(USER_ADMIN & BOT))
    check("② 账号面整体不进手面 —— 手连『有哪些用户』都不该看得见",
          (USER_ADMIN | USER_AUTH).isdisjoint(HAND), sorted((USER_ADMIN | USER_AUTH) & HAND))
    check("③ 登录三件必须在 panel 面 —— 用户表在私域,公网机读不到,登录只能问大脑",
          USER_AUTH <= BOT, sorted(USER_AUTH - BOT))
    check("④ 「我的手」进 panel 面(配钥匙 ≠ 造人;判据见 persona.HAND_INTENTS)",
          HANDS <= BOT, sorted(HANDS - BOT))
    check("⑤ 「我的手」不进手面 —— 手不该能给自己再签一把钥匙",
          HANDS.isdisjoint(HAND), sorted(HANDS & HAND))
    # cron's write surface is the one capability domain that can write
    # and yet has zero tools on the bot surface. This assertion guards
    # exactly that decision: the bot is an LLM, and giving it the ability
    # to create a scheduled prompt would let the injection surface
    # self-replicate — one successful injection leaves behind a backdoor
    # that reruns itself daily. A board action reaching the bot surface
    # changes an existing card's state; a cron write is an instruction to
    # run in the future — not the same risk tier, and the former's
    # precedent must never be used to justify the latter.
    #
    # four read-only tools were already released to the bot (the snapshot
    # only exposes a has_prompt boolean, and without them the public side
    # couldn't answer "what's scheduled to run"; on-demand body reads
    # follow the same precedent as board cards). So the assertion split
    # from whole-domain isolation into two, read and write — splitting is
    # what stops someone from casually widening the write side alongside the group
    check("cron 写面隔离:不进 Bot 面 / 不进手面;全域仍 ⊆ 座舱面",
          CRON == set(P.CRON_READ) | set(P.CRON_WRITE)
          and set(P.CRON_WRITE).isdisjoint(BOT) and CRON.isdisjoint(HAND) and CRON <= COCK,
          str(sorted((set(P.CRON_WRITE) & BOT) | (CRON & HAND))))
    check("cron 只读四件在 Bot 面(公网要答得出「系统在我不看时干什么」)",
          set(P.CRON_READ) <= BOT, str(sorted(set(P.CRON_READ) - BOT)))
    check("cron 无 cron_list(列表在快照里,同一份数据不开第二个出口)", "cron_list" not in CRON)
    # the agent relay: the panel surface must have all of it, since the
    # relay is the cockpit's sole ask/execute channel. Three tools were
    # also given to the hand, letting the CLI and an action bot share the
    # same backend gateway. A separate command's job remains the pending
    # HITL inbox, not directly operating an agent run. The old assertion's
    # subject was "the LLM inside the panel"; that LLM has since been
    # removed, and the old assertion, left as written, ended up blocking
    # the very panel process that actually needs this
    check("agent 中继:手面与 panel 面都能走完整中继(`/brain`/Action bot 等价);`/next` 仍只用 pending HITL",
          AGENT <= HAND and AGENT <= COCK and AGENT <= BOT,
          str(sorted((AGENT & HAND) | (AGENT - BOT))))
    check("surface_for(hand)=HAND_SURFACE · surface_for(orchestrator)=COCKPIT_SURFACE",
          set(P.surface_for("hand")) == HAND and set(P.surface_for("orchestrator")) == COCK)
    # the key blindness invariant: write and housekeeping primitives are
    # never on the hand surface. Everything allowed onto it is subtracted
    # from the leak set, and each one points to its own criterion:
    # read-only team consultation, WorkItem intake, planning, undo/audit
    # plus acceptance, and discussion/consultation (synchronous, no card
    # written, the criterion no longer points at them).
    #
    # team and consult were removed from the leak set — this is not
    # loosening the gate: each is now covered by its own named positive
    # assertion above, and pulling either back would still fail. The leak
    # set guards against something slipping in that nobody explicitly
    # judged; anything judged gets its own named assertion instead
    leaks = HAND & ((DEM - UNDO - {"kanban_unblock"}) | SQUAD | DECLARE | RECORDS | CONTEXT
                    | (WORKITEM - HAND_WI - HAND_ACCEPT) | NOTEBOOK_W)
    check("手面零泄漏(无其余写原语、无声明/Records/Context/笔记写、无 WorkItem update/cancel)",
          not leaks, str(leaks))

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    sys.exit(0 if ok == n else 1)


if __name__ == "__main__":
    main()
