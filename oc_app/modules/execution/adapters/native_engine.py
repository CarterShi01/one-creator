"""ExecutionEngine over the native run, lease, mailbox and Prefect adapters."""

from __future__ import annotations

from . import lease, mailbox, plan_gateway, prefect_execution, run


class NativeExecutionEngine:
    def card_observation(self, card_id, *, board): return run.card_observation(card_id, board=board)
    def check_run(self, card_id, run_id, *, board): return run.check_run(card_id, run_id, board=board)
    def renew(self, board, card_id, holder, run_id): return lease.renew(board, card_id, holder, run_id)
    def complete(self, card_id, result, **facts): return run.complete(card_id, result, **facts)
    def block(self, card_id, reason, **facts): return run.block(card_id, reason, **facts)
    def held_by(self, board, card_id): return lease.held_by(board, card_id)
    def cancel(self, card_id, **facts): return run.cancel(card_id, **facts)
    def unblock(self, card_id, **facts): return run.unblock(card_id, **facts)
    def emit_event(self, card_id, kind, **facts): return run.emit_event(card_id, kind, **facts)
    def awaiting_hand_multi(self, boards, *, limit): return run.awaiting_hand_multi(boards, limit=limit)
    def prioritize_owned_multi(self, cards, *, holder): return lease.prioritize_owned_multi(cards, holder=holder)
    def split_and_acquire_multi(self, cards, *, holder): return lease.split_and_acquire_multi(cards, holder=holder)
    def owned_keys_multi(self, cards, *, holder): return lease.owned_keys_multi(cards, holder=holder)
    def blocked_cards(self, *, board): return plan_gateway.blocked_cards(board=board)
    def pending_rows(self, board, card_id): return mailbox.pending_rows(board, card_id)
    def append_runner_notes(self, board, card_id, holder, run_id, text):
        return mailbox.append_runner_notes(board, card_id, holder, run_id, text)
    def append_control_notes(self, board, card_id, actor, text):
        return mailbox.append_control_notes(board, card_id, actor, text)
    def events_since(self, *, since_id, board, limit, kinds):
        return run.events_since(since_id=since_id, board=board, limit=limit, kinds=kinds)
    def is_external_run(self, run_id): return prefect_execution.is_prefect_run(run_id)
    def split_runner_ref(self, runner_id): return prefect_execution.split_runner_ref(runner_id)
    def verify_external(self, run_id, board, card_id): return prefect_execution.verify(run_id, board, card_id)
    def resume_external(self, run_id, answer): return prefect_execution.resume(run_id, answer)
    def cancel_subgraph(self, root_id, *, board, limit=1000):
        return run.cancel_subgraph(root_id, board=board, limit=limit)


__all__ = ["NativeExecutionEngine"]
