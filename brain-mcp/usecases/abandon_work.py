"""Use cases for abandoning or canceling WorkItems.

These two actions are not the same thing, and must not be merged:
  - `abandon_plan` -- this goal has been achieved; the remaining cards just aren't going to be done
    (the WorkItem stays active).
  - `run_cancel` -- this goal isn't happening at all (the WorkItem transitions to canceled).
"""

import workitem_operations as OPS

_CANCEL = None


def configure(*, cancel):
    """Bind the host-composed oc_app cancel operation."""
    if not callable(cancel):
        raise TypeError("cancel must be callable")
    global _CANCEL
    _CANCEL = cancel


def run_abandon_plan(service, workitem_ref, reason, actor="workitem-runtime"):
    """Still goes through `workitem_operations` -- it never writes any WorkItem field at all (it voids
    descendant cards and converges the root to done, but the WorkItem itself stays active), so it
    doesn't fall into any write-kind category and was out of scope for the citizen migration.
    """
    return OPS.abandon_plan(service, workitem_ref, reason, actor)


def run_cancel(workitem_ref, expected_revision):
    """The implementation has moved into the citizen model; this is now pure delegation.

    Both `workitem_operations.cancel` and `workitem_service.cancel` have been removed; the successor
    is `workitem.manager.workitem_cancel` (a `@transition`): the subgraph gets voided before the
    state transition happens, so a failed archive leaves the whole thing un-migrated rather than
    leaving behind the mismatch of "the WorkItem says canceled but its cards are still running."

    `service` / `actor` were dropped from the signature, for the same reason as `accept_work.run`:
      - `service` means "which runtime to use," which is decided at wiring time, not something every
        call needs to carry.
      - `actor` is pinned by the citizen model to `workitem-runtime` -- ownership shouldn't be
        something the caller gets to declare.

    Ports are deliberately not wired here -- that's the assembly layer's job (`app/wiring.py`); use
    cases never import `app` (a structural invariant: write orchestration never touches the assembly
    layer).
    """
    if _CANCEL is None:
        raise RuntimeError("WorkItem cancel use case is not composed")
    return _CANCEL(workitem_ref, expected_revision)
