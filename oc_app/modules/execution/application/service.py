"""Execution process-manager workflows, independent of Contexture transport."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from oc_app.modules.work_plan.api import WorkPlanAPI
from oc_app.modules.workitem.api import WorkItemAPI

from ..domain import parse_board, pending, routing
from .actor import ExecutionActor
from .orchestration import ExecutionOrchestrationApplication
from .ports import ActivityPlacement, ExecutionEngine, ExecutionProfileCatalog


@dataclass(slots=True)
class ExecutionApplication:
    engine: ExecutionEngine
    work_plan_api: WorkPlanAPI
    workitem_api: WorkItemAPI
    activity: ActivityPlacement
    profiles: ExecutionProfileCatalog
    actor: Callable[[], ExecutionActor]
    clock: Callable[[], str]
    orchestration_service: ExecutionOrchestrationApplication | None = None

    def _orchestration_service(self) -> ExecutionOrchestrationApplication:
        if self.orchestration_service is None:
            raise RuntimeError("WorkExecution orchestration is not configured")
        return self.orchestration_service

    def create_orchestration(self, **command: object) -> dict:
        return self._orchestration_service().create(**command)

    def orchestration(self, orchestration_id: str) -> dict:
        return self._orchestration_service().get(orchestration_id)

    def orchestration_usage(self, orchestration_id: str) -> dict:
        return self._orchestration_service().usage(orchestration_id)

    def orchestrations(self, **query: object) -> dict:
        return self._orchestration_service().list(**query)

    def append_orchestration_step(self, orchestration_id: str, **command: object) -> dict:
        return self._orchestration_service().append_step(orchestration_id, **command)

    def close_orchestration(self, orchestration_id: str, **command: object) -> dict:
        return self._orchestration_service().close(orchestration_id, **command)

    def parse_pending(self, notes: list[dict[str, Any]]) -> dict:
        entries, resolved = pending.parse(notes)
        return {"count": len(entries), "pending": entries, "resolved_request_ids": sorted(resolved)}

    def card_observation(self, card_id: str, board: str) -> dict:
        self._authorize(board)
        return self.engine.card_observation(card_id, board=board)

    def check_run(self, card_id: str, run_id: str, board: str) -> dict:
        self._authorize(board)
        if self.engine.is_external_run(run_id):
            verdict = self.engine.verify_external(run_id, board, card_id)
            return {"alive": bool(verdict.get("ok")), "status": verdict.get("state"),
                    "current_run_id": run_id if verdict.get("ok") else None,
                    "reason": verdict.get("reason")}
        return self.engine.check_run(card_id, run_id, board=board)

    def renew_run(self, card_id: str, run_id: str, runner_id: str, board: str) -> dict:
        self._authorize(board)
        _stable, flow_id = self.engine.split_runner_ref(runner_id)
        if flow_id == run_id:
            return self.engine.verify_external(run_id, board, card_id)
        return self.engine.renew(board, card_id, self._runner_holder(runner_id), run_id)

    def complete_card(self, *, card_id: str, run_id: str, runner_id: str, result: str,
                      board: str, summary: str | None = None) -> dict:
        self._authorize(board)
        _stable, flow_id = self.engine.split_runner_ref(runner_id)
        if flow_id == run_id:
            verdict = self.engine.verify_external(run_id, board, card_id)
            if not verdict.get("ok"):
                return {"ok": False, "stale": True, "reason": verdict.get("reason")}
            changed = self.work_plan_api.set_card_status(card_id, "done", board=board)
            if changed.get("ok"):
                self.work_plan_api.annotate(card_id, board=board, run_id=run_id,
                                            result=result, summary=summary or result)
                self.engine.emit_event(card_id, "done", payload={"result": result, "summary": summary},
                                       run_id=run_id, board=board)
            return {"ok": bool(changed.get("ok")), **({} if changed.get("ok") else {"error": changed.get("error")})}
        return self.engine.complete(card_id, result, summary=summary, expected_run_id=run_id,
                                    board=board, holder=self._runner_holder(runner_id))

    def block_card(self, *, card_id: str, run_id: str, runner_id: str, reason: str,
                   board: str, question: str | None = None, options: list | None = None,
                   kind: str | None = None, source: str | None = None,
                   request_id: str | None = None, resume: dict | None = None,
                   tool_call: dict | None = None) -> dict:
        self._authorize(board)
        stable, flow_id = self.engine.split_runner_ref(runner_id)
        request = None
        if str(question or "").strip():
            request = pending.build_request(
                request_id=request_id or f"{card_id}:{run_id}", card=card_id, board=board,
                run_id=run_id, kind=kind or "input", question=question, options=options,
                tool_call=tool_call, source=source or ("acp" if flow_id == run_id else "hand"),
                resume=resume,
            )
        if flow_id == run_id:
            verdict = self.engine.verify_external(run_id, board, card_id)
            if not verdict.get("ok"):
                return {"ok": False, "stale": True, "reason": verdict.get("reason")}
            if request is not None:
                written = self.engine.append_control_notes(
                    board, card_id, stable or runner_id, pending.request_body(request)
                )
                if not written.get("ok"):
                    return {"ok": False, "error": "hitl-request-write-failed", "detail": written.get("error")}
            changed = self.work_plan_api.set_card_status(card_id, "blocked", board=board)
            if changed.get("ok"):
                self.engine.emit_event(card_id, "blocked", payload={"reason": reason},
                                       run_id=run_id, board=board)
            return {"ok": bool(changed.get("ok")), **({} if changed.get("ok") else {"error": changed.get("error")})}
        if request is not None:
            written = self.engine.append_runner_notes(
                board, card_id, self._runner_holder(runner_id), run_id,
                pending.request_body(request),
            )
            if not written.get("ok"):
                return {"ok": False, "error": "hitl-request-write-failed", "detail": written.get("error")}
        return self.engine.block(card_id, reason, expected_run_id=run_id, board=board,
                                 holder=self._runner_holder(runner_id))

    def control_complete_card(self, *, card_id: str, run_id: str, result: str,
                              board: str, summary: str | None = None) -> dict:
        holder = self._founder_control_holder(board, card_id, run_id)
        return self.engine.complete(card_id, result, summary=summary, expected_run_id=run_id,
                                    board=board, holder=holder)

    def control_block_card(self, *, card_id: str, run_id: str, reason: str, board: str) -> dict:
        holder = self._founder_control_holder(board, card_id, run_id)
        return self.engine.block(card_id, reason, expected_run_id=run_id,
                                 board=board, holder=holder)

    def cancel_card(self, *, card_id: str, board: str, reason: str | None = None) -> dict:
        self._authorize(board)
        actor = self.actor()
        result = self.engine.cancel(
            card_id, board=board, holder={"user": actor.principal_id, "hand": "control"}
        )
        if reason and result.get("ok"):
            self.engine.emit_event(card_id, "status", payload={"reason": reason, "to": "archived"},
                                   by=actor.principal_id, board=board)
        return result

    def unblock_card(self, *, card_id: str, board: str, reason: str | None = None) -> dict:
        self._authorize(board)
        return self.engine.unblock(
            card_id, reason=reason, board=board,
            holder={"user": self.actor().principal_id, "hand": "control"},
        )

    def pending_work(self, *, project: str | None = None, board: str | None = None,
                     limit: int = 50) -> dict:
        rows = []
        for board_name in self._visible_boards(project, board):
            for card in self.engine.blocked_cards(board=board_name):
                found, _resolved = pending.parse(self.engine.pending_rows(board_name, card["id"]))
                live = (self.engine.card_observation(card["id"], board=board_name).get("card") or {}).get("run_id")
                for request in found:
                    if request.get("run_id") and request.get("run_id") != live:
                        continue
                    rows.append({**request, "board": board_name, "card": card["id"],
                                 "card_title": card.get("title"), "assignee": card.get("assignee")})
        rows.sort(key=lambda value: (str(value.get("asked_at") or ""), str(value.get("card") or "")))
        selected = rows[:max(1, min(int(limit), 200))]
        return {"count": len(selected), "pending": selected}

    def respond_work(self, *, card_id: str, request_id: str, board: str,
                     option_id: str | None = None, text: str | None = None) -> dict:
        self._authorize(board)
        found, _resolved = pending.parse(self.engine.pending_rows(board, card_id))
        request = next((row for row in found if str(row.get("request_id")) == str(request_id)), None)
        if request is None:
            return {"ok": False, "error": "no-such-pending-request", "request_id": request_id}
        if invalid := pending.validate_answer(request, option_id=option_id, text=text):
            return {"ok": False, "error": "invalid-answer", "detail": invalid}
        option = pending.pick_option(request, option_id) if option_id else None
        answer = {"request_id": request_id, "kind": request.get("kind"), "option_id": option_id,
                  "option_kind": (option or {}).get("kind"), "text": str(text or "")[:2000],
                  "by": self.actor().principal_id, "at": self.clock()}
        written = self.engine.append_control_notes(
            board, card_id, answer["by"], pending.resolved_body(answer)
        )
        if not written.get("ok"):
            return {"ok": False, "error": "pending-resolution-write-failed", "detail": written.get("error")}
        if self.engine.is_external_run(request.get("run_id")):
            changed = self.work_plan_api.set_card_status(card_id, "running", board=board)
            if not changed.get("ok"):
                return {"ok": False, "error": "pending-resume-card-failed", "detail": changed.get("error")}
            resumed = self.engine.resume_external(request["run_id"], answer)
            return {"ok": bool(resumed.get("ok")), "request_id": request_id,
                    "unblocked": {"ok": True, "status": "running"}, "prefect": resumed}
        unblocked = self.engine.unblock(
            card_id, reason=f"hitl.resolved:{request_id}", board=board,
            holder={"user": answer["by"], "hand": "control"},
        )
        return {"ok": bool(unblocked.get("ok")), "request_id": request_id, "unblocked": unblocked}

    def work_changes(self, *, board: str, since_event_id: int = 0, limit: int = 200,
                     kinds: list[str] | None = None) -> dict:
        self._authorize(board)
        return {"board": board, "events": self.engine.events_since(
            since_id=max(0, int(since_event_id)), board=board,
            limit=max(1, min(int(limit), 500)), kinds=set(kinds or ()) or None)}

    def report_work(self, *, card_id: str, kind: str, board: str,
                    need: str | None = None, body: str | None = None,
                    crosses: list[str] | None = None, suggest_role: str | None = None,
                    target_project: str | None = None, run_id: str | None = None) -> dict:
        self._authorize(board)
        payload = {key: value for key, value in {"need": need, "body": body}.items() if value}
        return self.engine.emit_event(
            card_id, kind, payload=payload, by=self.actor().principal_id,
            crosses=crosses, suggest_role=suggest_role, target_project=target_project,
            idempotency_key=(f"{card_id}:discovery:{need[:80]}" if kind == "discovery" and need else None),
            run_id=run_id, board=board,
        )

    def card_done(self, workitem: dict) -> bool:
        runtime = workitem.get("runtime") or {}
        board = str(runtime.get("board_ref") or "").removeprefix("kanban://")
        root = str(runtime.get("root_card_ref") or "").rsplit("/", 1)[-1]
        self._authorize(board)
        return (self.engine.card_observation(root, board=board).get("card") or {}).get("status") == "done"

    def cancel_subgraph(self, workitem: dict) -> dict:
        runtime = workitem.get("runtime") or {}
        board = str(runtime.get("board_ref") or "").removeprefix("kanban://")
        root = str(runtime.get("root_card_ref") or "").rsplit("/", 1)[-1]
        self._authorize(board)
        if not root:
            return {"ok": True, "root_id": None, "archived": [], "failed": []}
        return self.engine.cancel_subgraph(root, board=board)

    def next_work(self, *, project: str | None = None, board: str | None = None,
                  executor: str | None = None, automated: bool = False,
                  limit: int = 1, runner_id: str | None = None,
                  hand_ref: str | None = None, runtime_host_ref: str | None = None,
                  claim: bool = True) -> dict:
        maximum = max(1, min(int(limit), 32))
        boards = self._visible_boards(project, board)
        candidates = list(
            self.engine.awaiting_hand_multi(boards, limit=maximum).get("awaiting") or []
        )
        holder = self._holder(runner_id, automated)
        stable_runner, flow_id = self.engine.split_runner_ref(runner_id)
        policy_stats = routing_stats = None
        if automated:
            policies = self._policies()
            accepted = []
            policy_stats = {
                "mode_b_or_unset": 0,
                "inactive_or_unknown": 0,
                "hand_not_allowed": 0,
                "executor_not_allowed": 0,
                "runtime_host_not_allowed": 0,
            }
            for card in candidates:
                policy = policies.get(str(card.get("board") or ""))
                if policy is None:
                    policy_stats["inactive_or_unknown"] += 1
                elif policy["autonomy"] != "mode-a":
                    policy_stats["mode_b_or_unset"] += 1
                elif policy["allowed_hand_refs"] and hand_ref not in policy["allowed_hand_refs"]:
                    policy_stats["hand_not_allowed"] += 1
                elif policy["allowed_executor_kinds"] and executor not in policy["allowed_executor_kinds"]:
                    policy_stats["executor_not_allowed"] += 1
                elif (policy["allowed_runtime_host_refs"] and
                      runtime_host_ref not in policy["allowed_runtime_host_refs"]):
                    policy_stats["runtime_host_not_allowed"] += 1
                else:
                    accepted.append(card)
            candidates, routing_stats = routing.filter_by_placement(
                accepted,
                # Activity stores the stable machine seat. The Prefect suffix
                # identifies one execution attempt and belongs in the lease
                # holder/fencing path, not machine placement matching.
                runner_id=stable_runner,
                executor=executor,
                hand_ref=hand_ref,
                runtime_host_ref=runtime_host_ref,
                project=str(project or (board or "").split("/", 1)[0]),
                placements_for_role=self.profiles.placements_for_role,
                owned_keys=self.engine.owned_keys_multi(accepted, holder=holder),
                nodes=self.activity.schedulable_nodes(),
                policies=policies,
            )
        elif executor:
            candidates = [
                card for card in candidates
                if str(card.get("assignee") or "") == str(executor)
            ]

        if claim and automated and flow_id:
            fresh, leased = [], []
            for candidate in candidates:
                if len(fresh) >= maximum:
                    break
                current = self.work_plan_api.card_context(candidate["id"], candidate["board"])
                status = current.get("status")
                previous_run = str(current.get("run_id") or "")
                if status == "running" and previous_run == flow_id:
                    fresh.append({**candidate, "run_id": flow_id})
                    continue
                if status == "running" and self.engine.is_external_run(previous_run):
                    verdict = self.engine.verify_external(
                        previous_run, candidate["board"], candidate["id"]
                    )
                    if verdict.get("reason") == "flow-or-card-superseded":
                        changed = self.work_plan_api.set_card_status(
                            candidate["id"], "blocked", board=candidate["board"]
                        )
                        if changed.get("ok"):
                            self.engine.emit_event(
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
                changed = self.work_plan_api.set_card_status(
                    candidate["id"], "running", board=candidate["board"]
                )
                if changed.get("ok"):
                    self.work_plan_api.annotate(
                        candidate["id"], board=candidate["board"], run_id=flow_id
                    )
                    fresh.append({**candidate, "run_id": flow_id})
            return self._claim_result(
                project, board, boards, fresh, leased, True,
                policy_stats, routing_stats,
            )

        candidates = self.engine.prioritize_owned_multi(candidates, holder=holder)[:maximum]
        fresh, leased = (
            self.engine.split_and_acquire_multi(candidates, holder=holder)
            if claim else (candidates, [])
        )
        return self._claim_result(
            project, board, boards, fresh, leased, automated,
            policy_stats, routing_stats, claim,
        )

    def _authorize(self, board: str) -> None:
        project, _unit = parse_board(board)
        actor = self.actor()
        if not actor.founder and project not in actor.allowed_projects:
            raise PermissionError("caller is not scoped to this Execution project")

    def _visible_boards(self, project: str | None, board: str | None) -> list[str]:
        requested = str(board or "").strip()
        requested_project = str(project or "").strip().removeprefix("project://")
        boards = []
        for item in self.workitem_api.list_workitems(requested_project or None).get("workitems", []):
            if item.get("status") != "active":
                continue
            candidate = str((item.get("runtime") or {}).get("board_ref") or "").removeprefix("kanban://")
            if not candidate:
                continue
            if requested and candidate != requested:
                continue
            boards.append(candidate)
        return boards

    def _policies(self) -> dict[str, dict]:
        out = {}
        for item in self.workitem_api.list_workitems().get("workitems", []):
            if item.get("status") != "active":
                continue
            policy = item.get("execution_policy") or {}
            board = str((item.get("runtime") or {}).get("board_ref") or "").removeprefix("kanban://")
            out[board] = {
                "autonomy": item.get("autonomy"),
                "allowed_hand_refs": tuple(policy.get("allowed_hand_refs") or ()),
                "preferred_hand_refs": tuple(policy.get("preferred_hand_refs") or ()),
                "allowed_executor_kinds": tuple(policy.get("allowed_executor_kinds") or ()),
                "preferred_executor_kinds": tuple(policy.get("preferred_executor_kinds") or ()),
                "allowed_runtime_host_refs": tuple(policy.get("allowed_runtime_host_refs") or ()),
                "preferred_runtime_host_refs": tuple(policy.get("preferred_runtime_host_refs") or ()),
                "tool_policy": dict(policy.get("tool_policy") or {}),
            }
        return out

    def _holder(self, runner_id: str | None, automated: bool) -> dict[str, str]:
        hand = str(runner_id or "").strip() if automated else "interactive"
        if automated and not hand:
            raise ValueError("automated claim requires stable runner_id")
        return {"user": self.actor().principal_id, "hand": hand}

    def _runner_holder(self, runner_id: str) -> dict[str, str]:
        stable = str(runner_id or "").strip()
        if not stable:
            raise ValueError("runner_id is required for an authoritative execution write")
        return {"user": self.actor().principal_id, "hand": stable}

    def _founder_control_holder(self, board: str, card_id: str, run_id: str) -> str:
        if not self.actor().founder:
            raise PermissionError("only the founder may take over an active Card run")
        self._authorize(board)
        held = self.engine.held_by(board, card_id)
        if not held or str(held.get("run_id") or "") != str(run_id or ""):
            raise ValueError("Card run is no longer current")
        holder = str(held.get("holder") or "").strip()
        if not holder:
            raise ValueError("Card has no active lease holder")
        return holder

    def _claim_result(self, project, board, boards, fresh, leased, automated,
                      policy_stats, routing_stats, claim=True) -> dict:
        return {
            "project": project, "board": board, "principal": self.actor().principal_id,
            "boards": boards, "count": len(fresh), "awaiting": fresh, "leased": leased,
            "claimed": bool(claim), "automated": bool(automated),
            "policy_filtered": policy_stats, "routing_filtered": routing_stats,
        }


__all__ = ["ExecutionApplication"]
