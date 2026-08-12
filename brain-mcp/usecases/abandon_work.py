"""Use cases for abandoning or canceling WorkItems.

These two actions are not the same thing -- don't merge them:
  - `abandon_plan` -- the goal was achieved; the remaining cards just won't be done
    (the WorkItem stays active).
  - `run_cancel`   -- the goal itself is off; the WorkItem moves to canceled.
"""

import workitem_operations as OPS


def run_abandon_plan(service, workitem_ref, reason, actor="workitem-runtime"):
    """Still goes through `workitem_operations` -- it never writes to any WorkItem field
    at all (it voids the descendant Cards and collapses root into done, while the
    WorkItem itself stays active), so it isn't any kind of write and falls outside
    the scope of the migration to citizen objects.
    """
    return OPS.abandon_plan(service, workitem_ref, reason, actor)


def run_cancel(workitem_ref, expected_revision):
    """The implementation has moved into the citizen object; this function is now a pure
    delegation.

    Both `workitem_operations.cancel` and `workitem_service.cancel` have been
    removed; the successor is `workitem.manager.workitem_cancel` (a @transition:
    the subgraph is voided before the state transition happens, so if archiving
    fails, nothing transitions at all -- there's no window where the WorkItem shows
    canceled while its cards are still running).

    `service` / `actor` were dropped from the signature, for the same reason as in
    `accept_work.run`:
      - `service` decides which runtime to use, which is a wiring-time decision, not
        something passed on every call.
      - `actor` is pinned by the citizen object to `workitem-runtime` -- ownership
        should never be something the caller gets to declare.

    Ports are NOT wired up here -- that's the composition layer's job
    (`app/wiring.py`); use cases never import `app` (a structural invariant: write
    orchestration must never touch the composition layer).
    """
    import citizen_reflect as reflect
    from workitem.manager import WorkItemManager
    return reflect.call_write(WorkItemManager, "workitem_cancel", {
        "workitem_ref": workitem_ref,
        "expected_revision": expected_revision,
    })
