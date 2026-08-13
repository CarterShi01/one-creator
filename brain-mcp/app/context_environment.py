"""Resolve authenticated request facts into a bounded ContextEnvironment."""

from domain import ContextEnvironment


def resolve(*, principal, receiver="assistant", visibility="scoped", budget=12):
    """Build an environment without accepting persisted runtime handles."""
    principal_ref = str(principal or "").strip().lower()
    if not principal_ref.startswith("principal://"):
        principal_ref = "principal://%s" % principal_ref
    return ContextEnvironment(principal_ref=principal_ref, receiver=receiver,
                              visibility=visibility, budget=int(budget))