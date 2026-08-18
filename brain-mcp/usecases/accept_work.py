"""Use case: accept a completed WorkItem.

* The implementation has moved into the citizen. `workitem_operations.accept`
and `workitem_service.accept` were both deleted; the successor is
`workitem.manager.workitem_accept` (@transition, with all four runtime
preconditions going through the port).

This module remains because it's a slot in the usecase layer
(`selftest_architecture` pins the usecase module closed-set), and it's
the brain-mcp-side name for the act of "stamping approval." It is now
**pure delegation** -- stuffing any logic back into it would create a
second implementation.
"""

import citizen_reflect as reflect
from project.workitem.manager import WorkItemManager


def run(workitem_ref, artifact_index_ref, expected_revision):
    """**Ports are not wired here.** Wiring is the assembly layer's job
    (`app/wiring.py`); usecases never import `app` (invariant 2c: write
    orchestration never touches the assembly layer) -- callers either
    run through the composition root, or wire it themselves (which is
    exactly what offline selftests do).

    The `service` / `actor` parameters were both dropped:
      - `service` meant "which runtime to use," and that's a wiring-time
        decision, not something passed on every call
      - `actor` is pinned to `workitem-runtime` by the citizen -- "who
        stamped the approval" is a matter of attribution and shouldn't
        be left to the caller to decide (same rule as `created_by_ref`)
    """
    return reflect.call_write(WorkItemManager, "workitem_accept", {
        "workitem_ref": workitem_ref,
        "artifact_index_ref": artifact_index_ref,
        "expected_revision": expected_revision,
    })
