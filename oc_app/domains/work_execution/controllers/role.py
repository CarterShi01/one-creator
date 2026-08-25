"""WorkExecution's first native Contexture controller surface.

The parser deliberately accepts persisted NOTES rows rather than a Runner or
Cockpit-specific request.  Both clients therefore read the same append-only
Card truth and obtain the same pending/HITL projection.
"""

from typing import Any

from contexture import Role, Tool

from ..infrastructure import backlog, cards, lease, mailbox, run, routing
from ..models import pending
from ...activity.use_cases.activity import schedulable
from oc_app.use_cases.work_lifecycle import commit_plan
from ..infrastructure import prefect_execution


def _project_from_board(board: str) -> str:
    project, separator, unit = str(board or "").partition("/")
    if not separator or not project or not unit:
        raise ValueError("board must be '<project>/<workitem-unit>'")
    return project


def _authorize(tool: Tool, board: str) -> None:
    caller = tool.channels.caller()
    project = _project_from_board(board)
    if not caller.founder and project not in caller.allowed_projects:
        raise PermissionError("caller is not scoped to this WorkExecution project")


def _configure_backlog(tool: Tool) -> None:
    backlog.register_memory_space(unit_dir=tool.channels.work_execution_unit_path)


def _board_ref(item) -> str:
    return str(item.runtime.board_ref or "").removeprefix("kanban://")


def _visible_boards(tool: Tool, project: str | None, board: str | None) -> list[str]:
    """Resolve only active, caller-visible WorkItem execution boards.

    Cards are execution facts, but their project/owner boundary remains the
    WorkItem binding.  This avoids recreating the old global-board scan and
    keeps a Card address from becoming an authorization capability.
    """
    requested = str(board or "").strip()
    requested_project = str(project or "").strip().removeprefix("project://")
    caller = tool.channels.caller()
    boards = []
    for item in tool.channels.workitem_repository.items(requested_project or None):
        if item.status != "active":
            continue
        candidate = _board_ref(item)
        if not candidate:
            continue
        owner = str(item.created_by_ref).removeprefix("principal://").removeprefix("agent://")
        if not caller.founder and owner != caller.principal_id:
            continue
        if requested and candidate != requested:
            continue
        boards.append(candidate)
    return boards


def _holder(tool: Tool, runner_id: str | None, automated: bool) -> dict[str, str]:
    hand = str(runner_id or "").strip() if automated else "interactive"
    if automated and not hand:
        raise ValueError("automated claim requires stable runner_id")
    return {"user": tool.channels.caller().principal_id, "hand": hand}


def _role_placements(_tool: Tool, role: str) -> list[dict]:
    """Where a declared profile's work can be placed, primary hand first.

    Read from Team's class metadata rather than through its disclosure tree:
    placement is a fact about the declaration, and needs no server round trip.
    """
    from oc_app.domains.team.profiles import placements

    found = placements().get(role)
    if found is None:
        return []
    primary, fallbacks = found
    values = [{"hand": primary, "priority": 0}]
    values.extend({"hand": hand, "priority": index + 1}
                  for index, hand in enumerate(fallbacks))
    return [value for value in values if value.get("hand")]


def _policies(tool: Tool) -> dict[str, dict]:
    out = {}
    for item in tool.channels.workitem_repository.items():
        if item.status != "active":
            continue
        policy = item.execution_policy.model_dump(mode="json")
        out[_board_ref(item)] = {
            "autonomy": item.autonomy,
            "allowed_hand_refs": tuple(policy.get("allowed_hand_refs") or ()),
            "preferred_hand_refs": tuple(policy.get("preferred_hand_refs") or ()),
            "tool_policy": dict(policy.get("tool_policy") or {}),
        }
    return out


class ParsePending(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="parse-pending",
            description="Project Card NOTES rows into pending and resolved HITL requests.",
            read_only=True,
        )

    async def invoke(self, notes: list[dict[str, Any]]) -> dict:
        entries, resolved = pending.parse(notes)
        return {"count": len(entries), "pending": entries, "resolved_request_ids": sorted(resolved)}


class ObserveCard(Tool):
    def __init__(self) -> None:
        super().__init__(name="card-observation", description="Read one scoped Card plus its latest execution event.", read_only=True)

    async def invoke(self, card_id: str, board: str) -> dict:
        _authorize(self, board)
        _configure_backlog(self)
        return run.card_observation(card_id, board=board)


class CardContext(Tool):
    def __init__(self) -> None:
        super().__init__(name="card-context", description="Read the worker-facing context projection for one scoped Card.", read_only=True)

    async def invoke(self, card_id: str, board: str, session: bool = False,
                     receiver: str = "assistant", budget: int = 12) -> dict:
        del session, receiver, budget  # Context compilation is Card-native; no provider envelope is persisted here.
        _authorize(self, board)
        _configure_backlog(self)
        return cards.get(card_id, board=board)


class BoardSummary(Tool):
    def __init__(self) -> None:
        super().__init__(name="board-summary", description="Read scoped Card summaries for one bound WorkItem board.", read_only=True)

    async def invoke(self, board: str, *, status: str | None = None, limit: int = 200) -> dict:
        _authorize(self, board)
        _configure_backlog(self)
        rows = cards.list_cards(status=status, board=board, limit=max(1, min(int(limit), 500)))
        return {"board": board, "count": len(rows), "cards": rows}


class ProjectBoardSummary(Tool):
    def __init__(self) -> None:
        super().__init__(name="project-board-summary", description="Read Card summaries across all caller-visible bound boards in one Project.", read_only=True)

    async def invoke(self, project: str, *, limit_per_board: int = 200) -> dict:
        _configure_backlog(self)
        boards = _visible_boards(self, project, None)
        cards_out = []
        for board in boards:
            cards_out.extend(cards.list_cards(board=board, limit=max(1, min(int(limit_per_board), 500))))
        return {"project": project, "boards": boards, "count": len(cards_out), "cards": cards_out}


class CheckRun(Tool):
    def __init__(self) -> None:
        super().__init__(name="check-run", description="Check whether a scoped Card run remains authoritative.", read_only=True)

    async def invoke(self, card_id: str, run_id: str, board: str) -> dict:
        _authorize(self, board)
        _configure_backlog(self)
        if prefect_execution.is_prefect_run(run_id):
            verdict = prefect_execution.verify(run_id, board, card_id)
            return {"alive": bool(verdict.get("ok")), "status": verdict.get("state"),
                    "current_run_id": run_id if verdict.get("ok") else None,
                    "reason": verdict.get("reason")}
        return run.check_run(card_id, run_id, board=board)


def _runner_holder(tool: Tool, runner_id: str) -> dict[str, str]:
    stable = str(runner_id or "").strip()
    if not stable:
        raise ValueError("runner_id is required for an authoritative execution write")
    return {"user": tool.channels.caller().principal_id, "hand": stable}


class RenewRun(Tool):
    def __init__(self) -> None:
        super().__init__(name="renew-run", description="Explicitly renew one scoped Runner Card lease.")

    async def invoke(self, card_id: str, run_id: str, runner_id: str, board: str) -> dict:
        _authorize(self, board)
        _stable, flow_id = prefect_execution.split_runner_ref(runner_id)
        if flow_id == run_id:
            return prefect_execution.verify(run_id, board, card_id)
        return lease.renew(board, card_id, _runner_holder(self, runner_id), run_id)


class CompleteCard(Tool):
    def __init__(self) -> None:
        super().__init__(name="complete-card", description="Lease-fenced terminal completion of one scoped Card.")

    async def invoke(self, card_id: str, run_id: str, runner_id: str, result: str,
                     *, summary: str | None = None, board: str) -> dict:
        _authorize(self, board)
        _configure_backlog(self)
        _stable, flow_id = prefect_execution.split_runner_ref(runner_id)
        if flow_id == run_id:
            verdict = prefect_execution.verify(run_id, board, card_id)
            if not verdict.get("ok"):
                return {"ok": False, "stale": True, "reason": verdict.get("reason")}
            changed = cards.set_status(card_id, "done", board=board)
            if changed.get("ok"):
                backlog.annotate(card_id, run_id=run_id, result=result, summary=summary or result)
                run.emit_event(card_id, "done", payload={"result": result, "summary": summary},
                               run_id=run_id, board=board)
            return {"ok": bool(changed.get("ok")), **({} if changed.get("ok") else {"error": changed.get("error")})}
        return run.complete(card_id, result, summary=summary, expected_run_id=run_id,
                            board=board, holder=_runner_holder(self, runner_id))


class BlockCard(Tool):
    def __init__(self) -> None:
        super().__init__(name="block-card", description="Lease-fenced transition of one scoped Card to human-blocked.")

    async def invoke(self, card_id: str, run_id: str, runner_id: str, reason: str, *, board: str,
                     question: str | None = None, options: list | None = None, kind: str | None = None,
                     source: str | None = None, request_id: str | None = None, resume: dict | None = None,
                     tool_call: dict | None = None) -> dict:
        _authorize(self, board)
        _configure_backlog(self)
        _stable, flow_id = prefect_execution.split_runner_ref(runner_id)
        if flow_id == run_id:
            verdict = prefect_execution.verify(run_id, board, card_id)
            if not verdict.get("ok"):
                return {"ok": False, "stale": True, "reason": verdict.get("reason")}
            if str(question or "").strip():
                request = pending.build_request(
                    request_id=request_id or f"{card_id}:{run_id}", card=card_id, board=board,
                    run_id=run_id, kind=kind or "input", question=question, options=options,
                    tool_call=tool_call, source=source or "acp", resume=resume)
                written = mailbox.append_control_notes(
                    board, card_id, _stable or runner_id, pending.request_body(request))
                if not written.get("ok"):
                    return {"ok": False, "error": "hitl-request-write-failed",
                            "detail": written.get("error")}
            changed = cards.set_status(card_id, "blocked", board=board)
            if changed.get("ok"):
                run.emit_event(card_id, "blocked", payload={"reason": reason},
                               run_id=run_id, board=board)
            return {"ok": bool(changed.get("ok")), **({} if changed.get("ok") else {"error": changed.get("error")})}
        if str(question or "").strip():
            request = pending.build_request(
                request_id=request_id or f"{card_id}:{run_id}", card=card_id, board=board, run_id=run_id,
                kind=kind or "input", question=question, options=options, tool_call=tool_call,
                source=source or "hand", resume=resume)
            written = mailbox.append_runner_notes(board, card_id, _runner_holder(self, runner_id), run_id,
                                                  pending.request_body(request))
            if not written.get("ok"):
                return {"ok": False, "error": "hitl-request-write-failed", "detail": written.get("error")}
        return run.block(card_id, reason, expected_run_id=run_id, board=board,
                         holder=_runner_holder(self, runner_id))


def _founder_control_holder(tool: Tool, board: str, card_id: str, run_id: str) -> str:
    """Resolve the current lease for an explicit founder takeover.

    The returned holder is fed back into the same lease-fenced primitive used
    by a Runner.  Reading it here does not weaken the fence: ``run.complete``
    and ``run.block`` atomically verify both holder and opaque run id again
    before changing the Card.
    """

    caller = tool.channels.caller()
    if not caller.founder:
        raise PermissionError("only the founder may take over an active Card run")
    _authorize(tool, board)
    held = lease.held_by(board, card_id)
    if not held or str(held.get("run_id") or "") != str(run_id or ""):
        raise ValueError("Card run is no longer current")
    holder = str(held.get("holder") or "").strip()
    if not holder:
        raise ValueError("Card has no active lease holder")
    return holder


class ControlCompleteCard(Tool):
    """Human fallback that deliberately takes over one currently leased run."""

    def __init__(self) -> None:
        super().__init__(
            name="control-complete-card",
            description="Founder takeover: complete one currently leased Card run.",
        )

    async def invoke(self, card_id: str, run_id: str, result: str, *,
                     board: str, summary: str | None = None) -> dict:
        _configure_backlog(self)
        holder = _founder_control_holder(self, board, card_id, run_id)
        return run.complete(
            card_id, result, summary=summary, expected_run_id=run_id,
            board=board, holder=holder,
        )


class ControlBlockCard(Tool):
    """Human fallback that deliberately takes over one currently leased run."""

    def __init__(self) -> None:
        super().__init__(
            name="control-block-card",
            description="Founder takeover: block one currently leased Card run.",
        )

    async def invoke(self, card_id: str, run_id: str, reason: str, *, board: str) -> dict:
        _configure_backlog(self)
        holder = _founder_control_holder(self, board, card_id, run_id)
        return run.block(
            card_id, reason, expected_run_id=run_id, board=board, holder=holder,
        )


class CancelCard(Tool):
    """Founder control action: archive a Card and fence its former run."""

    def __init__(self) -> None:
        super().__init__(name="cancel-card", description="Archive one scoped Card and fence its active run.")

    async def invoke(self, card_id: str, board: str, reason: str | None = None) -> dict:
        _authorize(self, board)
        _configure_backlog(self)
        result = run.cancel(card_id, board=board, holder={"user": self.channels.caller().principal_id, "hand": "control"})
        if reason and result.get("ok"):
            run.emit_event(card_id, "status", payload={"reason": reason, "to": "archived"},
                           by=self.channels.caller().principal_id, board=board)
        return result


class UnblockCard(Tool):
    """Founder control action: return a blocked Card to DAG-derived readiness."""

    def __init__(self) -> None:
        super().__init__(name="unblock-card", description="Release one scoped blocked Card for re-execution.")

    async def invoke(self, card_id: str, board: str, reason: str | None = None) -> dict:
        _authorize(self, board)
        _configure_backlog(self)
        return run.unblock(card_id, reason=reason, board=board,
                           holder={"user": self.channels.caller().principal_id, "hand": "control"})


class ReassignCard(Tool):
    def __init__(self) -> None:
        super().__init__(name="reassign-card", description="Change the assigned Role on one scoped Card.")

    async def invoke(self, card_id: str, assignee: str, board: str) -> dict:
        _authorize(self, board)
        _configure_backlog(self)
        return cards.reassign(card_id, assignee, board=board)


class CardSubgraph(Tool):
    def __init__(self) -> None:
        super().__init__(name="card-subgraph", description="Read the bounded Card dependency subgraph rooted at one scoped Card.", read_only=True)

    async def invoke(self, card_id: str, board: str, limit: int = 1000) -> dict:
        _authorize(self, board)
        _configure_backlog(self)
        return cards.subgraph(card_id, board=board, limit=max(1, min(int(limit), 1000)))


class CommitPlan(Tool):
    """Write a validated Card DAG below a bound WorkItem root."""

    def __init__(self) -> None:
        super().__init__(name="commit-plan", description="Write or extend the validated Card DAG for one active WorkItem.")

    async def invoke(self, workitem_ref: str, subtasks: list[dict], planner_ref: str | None = None,
                     workflow_ref: str | None = None) -> dict:
        item = self.channels.workitem_repository.item(workitem_ref)
        project = str(item.project_ref).removeprefix("project://")
        caller = self.channels.caller()
        if not caller.founder and project not in caller.allowed_projects:
            raise PermissionError("caller is not scoped to this WorkItem project")
        return commit_plan(self.channels, workitem_ref=workitem_ref, subtasks=subtasks,
                           planner_ref=planner_ref, workflow_ref=workflow_ref)


class NextWork(Tool):
    def __init__(self) -> None:
        super().__init__(name="next-work", description="List and atomically claim the next ready Cards in caller-scoped WorkItems.")

    async def invoke(self, project: str | None = None, board: str | None = None,
                     executor: str | None = None, automated: bool = False,
                     limit: int = 1, runner_id: str | None = None,
                     hand_ref: str | None = None, claim: bool = True) -> dict:
        _configure_backlog(self)
        boards = _visible_boards(self, project, board)
        raw = run.awaiting_hand_multi(boards, limit=max(1, min(int(limit), 32)))
        candidates = list(raw.get("awaiting") or [])
        holder = _holder(self, runner_id, automated)
        policy_stats = None
        routing_stats = None
        if automated:
            policies = _policies(self)
            accepted = []
            policy_stats = {"mode_b_or_unset": 0, "inactive_or_unknown": 0, "hand_not_allowed": 0}
            for card in candidates:
                policy = policies.get(str(card.get("board") or ""))
                if policy is None:
                    policy_stats["inactive_or_unknown"] += 1
                elif policy["autonomy"] != "mode-a":
                    policy_stats["mode_b_or_unset"] += 1
                elif policy["allowed_hand_refs"] and hand_ref not in policy["allowed_hand_refs"]:
                    policy_stats["hand_not_allowed"] += 1
                else:
                    accepted.append(card)
            nodes = schedulable(self.channels.activity_repository.nodes(), now=self.channels.activity_clock())
            candidates, routing_stats = routing.filter_by_placement(
                accepted, runner_id=runner_id,
                executor=executor, hand_ref=hand_ref, project=str(project or (board or "").split("/", 1)[0]),
                placements_for_role=lambda role: _role_placements(self, role),
                owned_keys=lease.owned_keys_multi(accepted, holder=holder), nodes=nodes, policies=policies)
        elif executor:
            candidates = [card for card in candidates if str(card.get("assignee") or "") == str(executor)]
        _stable, flow_id = prefect_execution.split_runner_ref(runner_id)
        if claim and automated and flow_id:
            # The caller holds Prefect's global ``oc-work-claim`` concurrency
            # slot around this request. Re-read Card state inside that short
            # transaction; Kanboard updateTask has no CAS/version argument.
            fresh, leased = [], []
            for candidate in candidates:
                if len(fresh) >= max(1, min(int(limit), 32)):
                    break
                current = cards.get(candidate["id"], board=candidate["board"])
                status = current.get("status")
                previous_run = str(current.get("run_id") or "")
                if status == "running" and previous_run == flow_id:
                    # Recovery of the same Prefect attempt after the claim
                    # response was lost. Never create a second execution.
                    fresh.append({**candidate, "run_id": flow_id})
                    continue
                if status == "running" and prefect_execution.is_prefect_run(previous_run):
                    verdict = prefect_execution.verify(previous_run, candidate["board"], candidate["id"])
                    # An unavailable Prefect API is not proof that a run died.
                    # Only an authoritative non-live verdict may converge the
                    # Card out of running. Block it for human review instead of
                    # blindly replaying potentially external side effects.
                    if verdict.get("reason") == "flow-or-card-superseded":
                        changed = cards.set_status(candidate["id"], "blocked", board=candidate["board"])
                        if changed.get("ok"):
                            run.emit_event(
                                candidate["id"], "blocked",
                                payload={"reason": "runner.prefect_not_live",
                                         "previous_run_id": previous_run,
                                         "prefect_state": verdict.get("state")},
                                run_id=previous_run, board=candidate["board"],
                            )
                        leased.append({**candidate, "stale": True,
                                       "reason": "runner.prefect_not_live"})
                        continue
                if status != "ready":
                    leased.append(candidate)
                    continue
                changed = cards.set_status(candidate["id"], "running", board=candidate["board"])
                if changed.get("ok"):
                    backlog.annotate(candidate["id"], run_id=flow_id)
                    fresh.append({**candidate, "run_id": flow_id})
            return {"project": project, "board": board,
                    "principal": self.channels.caller().principal_id, "boards": boards,
                    "count": len(fresh), "awaiting": fresh, "leased": leased,
                    "claimed": True, "automated": True,
                    "policy_filtered": policy_stats, "routing_filtered": routing_stats}
        candidates = lease.prioritize_owned_multi(candidates, holder=holder)[:max(1, min(int(limit), 32))]
        fresh, leased = lease.split_and_acquire_multi(candidates, holder=holder) if claim else (candidates, [])
        return {"project": project, "board": board, "principal": self.channels.caller().principal_id,
                "boards": boards, "count": len(fresh),
                "awaiting": fresh, "leased": leased, "claimed": bool(claim),
                "automated": bool(automated), "policy_filtered": policy_stats,
                "routing_filtered": routing_stats}


class PendingWork(Tool):
    def __init__(self) -> None:
        super().__init__(name="pending-work", description="Read unresolved HITL requests from caller-scoped blocked Cards.", read_only=True)

    async def invoke(self, project: str | None = None, board: str | None = None, limit: int = 50) -> dict:
        _configure_backlog(self)
        rows = []
        for board_name in _visible_boards(self, project, board):
            for card in cards.blocked_cards(board=board_name):
                notes = mailbox.pending_rows(board_name, card["id"])
                found, resolved = pending.parse(notes)
                live = (run.card_observation(card["id"], board=board_name).get("card") or {}).get("run_id")
                for request in found:
                    if request.get("run_id") and request.get("run_id") != live:
                        continue
                    rows.append({**request, "board": board_name, "card": card["id"],
                                 "card_title": card.get("title"), "assignee": card.get("assignee")})
        rows.sort(key=lambda value: (str(value.get("asked_at") or ""), str(value.get("card") or "")))
        return {"count": len(rows[:max(1, min(int(limit), 200))]), "pending": rows[:max(1, min(int(limit), 200))]}


class RespondWork(Tool):
    def __init__(self) -> None:
        super().__init__(name="respond-work", description="Durably answer a pending HITL request, then release its Card for re-execution.")

    async def invoke(self, card_id: str, request_id: str, board: str,
                     option_id: str | None = None, text: str | None = None) -> dict:
        _authorize(self, board)
        _configure_backlog(self)
        found, _resolved = pending.parse(mailbox.pending_rows(board, card_id))
        request = next((item for item in found if str(item.get("request_id")) == str(request_id)), None)
        if request is None:
            return {"ok": False, "error": "no-such-pending-request", "request_id": request_id}
        invalid = pending.validate_answer(request, option_id=option_id, text=text)
        if invalid:
            return {"ok": False, "error": "invalid-answer", "detail": invalid}
        option = pending.pick_option(request, option_id) if option_id else None
        answer = {"request_id": request_id, "kind": request.get("kind"), "option_id": option_id,
                  "option_kind": (option or {}).get("kind"), "text": str(text or "")[:2000],
                  "by": self.channels.caller().principal_id, "at": self.channels.activity_clock()}
        written = mailbox.append_control_notes(board, card_id, answer["by"], pending.resolved_body(answer))
        if not written.get("ok"):
            return {"ok": False, "error": "pending-resolution-write-failed", "detail": written.get("error")}
        if prefect_execution.is_prefect_run(request.get("run_id")):
            changed = cards.set_status(card_id, "running", board=board)
            if not changed.get("ok"):
                return {"ok": False, "error": "pending-resume-card-failed",
                        "detail": changed.get("error")}
            resumed = prefect_execution.resume(request["run_id"], answer)
            return {"ok": bool(resumed.get("ok")), "request_id": request_id,
                    "unblocked": {"ok": True, "status": "running"}, "prefect": resumed}
        unblocked = run.unblock(card_id, reason=f"hitl.resolved:{request_id}", board=board,
                                holder={"user": answer["by"], "hand": "control"})
        return {"ok": bool(unblocked.get("ok")), "request_id": request_id, "unblocked": unblocked}


class WorkChanges(Tool):
    def __init__(self) -> None:
        super().__init__(name="work-changes", description="Read the append-only execution event cursor for one scoped Card board.", read_only=True)

    async def invoke(self, board: str, since_event_id: int = 0, limit: int = 200,
                     kinds: list[str] | None = None) -> dict:
        _authorize(self, board)
        return {"board": board, "events": run.events_since(since_id=max(0, int(since_event_id)),
                board=board, limit=max(1, min(int(limit), 500)), kinds=set(kinds or ()) or None)}


class ReportWork(Tool):
    def __init__(self) -> None:
        super().__init__(name="report-work", description="Append a scoped execution discovery/report event without mutating Card state.")

    async def invoke(self, card_id: str, kind: str, board: str, *, need: str | None = None,
                     body: str | None = None, crosses: list[str] | None = None,
                     suggest_role: str | None = None, target_project: str | None = None,
                     run_id: str | None = None) -> dict:
        _authorize(self, board)
        _configure_backlog(self)
        payload = {key: value for key, value in {"need": need, "body": body}.items() if value}
        return run.emit_event(card_id, kind, payload=payload, by=self.channels.caller().principal_id,
                              crosses=crosses, suggest_role=suggest_role,
                              target_project=target_project,
                              idempotency_key=(f"{card_id}:discovery:{need[:80]}" if kind == "discovery" and need else None),
                              run_id=run_id, board=board)


class WorkExecutionRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="work-execution",
            description="Own Card/DAG execution state, leases, mailbox/HITL, and execution events.",
            instructions=(
                "WorkItem owns the declared outcome and RuntimeBinding; WorkExecution owns only "
                "the bound Card/DAG runtime truth. Runner and Cockpit are clients, never owners."
            ),
            tools=[ParsePending(), ObserveCard(), CardContext(), BoardSummary(), ProjectBoardSummary(), CheckRun(), RenewRun(), CompleteCard(), BlockCard(), ControlCompleteCard(), ControlBlockCard(), CancelCard(), UnblockCard(), ReassignCard(), CardSubgraph(), CommitPlan(),
                   NextWork(), PendingWork(), RespondWork(), WorkChanges(), ReportWork()],
        )
