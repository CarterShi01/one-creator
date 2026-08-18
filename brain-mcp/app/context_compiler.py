"""Compile host context and provider-neutral session envelopes."""

from domain import ContextConfig, SessionEnvelope

import context_environment


def _compile_pack(protocol, subject, *, principal, visibility="scoped", budget=12,
                  receiver="assistant"):
    """Validate persisted configuration and return the canonical ContextPack."""
    ContextConfig.from_mapping(subject.context, host_kind=subject.scheme())
    environment = context_environment.resolve(principal=principal, receiver=receiver,
                                              visibility=visibility, budget=budget)
    return protocol.compile(subject, environment)


def compile_host(protocol, subject, *, principal, visibility="scoped", budget=12,
                 receiver="assistant"):
    """Validate persisted configuration before producing one plain JSON pack."""
    return _compile_pack(protocol, subject, principal=principal, visibility=visibility,
                         budget=budget, receiver=receiver).to_dict()


def compile_session(protocol, subject, *, principal, visibility="scoped", budget=12,
                    receiver="assistant", subject_projection=None, runtime_policy=None):
    """Compile one selected host into the shared provider-neutral session boundary."""
    pack = _compile_pack(protocol, subject, principal=principal, visibility=visibility,
                         budget=max(0, min(int(budget), 64)), receiver=receiver)
    projection = subject_projection or {"ref": pack.subject_ref}
    return SessionEnvelope(subject=projection, context=pack,
                           runtime_policy=runtime_policy or {}).to_dict()


def compile_workitem_session(card, board, *, principal, receiver="assistant",
                             budget=12, store=None):
    """Resolve a Card's WorkItem host and compile one bounded SessionEnvelope."""
    import workitem_boards
    from project.workitem.context import WorkItemContext
    from project.workitem.model import WorkItem, workitem_ref

    manifest = workitem_boards.workitem_for_board(board, store=store)
    if manifest is None:
        raise KeyError("workitem-not-found")
    ref = workitem_ref(manifest["project_ref"], manifest["id"])
    subject = WorkItem(ref=ref, **manifest)
    return compile_session(
        WorkItemContext(), subject, principal=principal, receiver=receiver, budget=budget,
        subject_projection={"workitem_ref": ref, "card": card},
        runtime_policy={"tool_policy": card.get("tool_policy") or {}})