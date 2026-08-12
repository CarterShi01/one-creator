"""The `area://` / `goal://` resource surface -- **now fully delegated to reflection**.

This used to be roughly 170 lines of hand-written implementation, with one URI branch
each in `templates()` / `list_()` / `read()`. It now contains zero lines of business
logic: everything forwards to `reflect` + `GoalManager`, and the real source of truth
lives on the `@read` decorators in `goal/manager.py`.

## Why this module still exists instead of being deleted

The original plan was to delete it. In practice, four consumers still depend on it
through the module interface:

    server.py:164                      context://index's aggregation (extra_resource_modules)
    tests/selftest_context_resources   same as above
    tests/selftest_disclosure_resources calls read() directly, driven by a fixture
    app/goal_resources_api.py          the registration entry point

Changing those four call sites to consume `GoalManager` directly is separate work (the
context aggregation's provider protocol needs to grow a "comes from a Manager" shape
first). The invariant that matters -- "there is only one implementation" -- is already
satisfied by delegation regardless of whether this file is deleted. **Keeping one
zero-logic adapter around is safer than touching four consumers just to remove it.**

## A machine-enforced guarantee of a single implementation

`domain/ops/selftest_domain_kernel.py` asserts this module contains no URI literals at
all -- if anyone ever slips a "temporary" implementation back in here, that assertion
goes red immediately.
"""
from __future__ import annotations

import citizen_reflect as reflect
import resource_contract as RESOURCE

ResourceNotFound = RESOURCE.ResourceNotFound


def _manager():
    """Get the GoalManager, and while doing so make sure the egress port is injected.

    Why injection happens here rather than solely in `wiring.wire()`: this module is
    the brain-mcp-side adapter, with egress right at hand, whereas its callers
    (context aggregation, two selftests) don't necessarily go through the
    composition root. Port injection is idempotent, so repeat calls cost nothing.

    The direction is still correct: **brain-mcp does the injecting; the declaration
    layer only declares what it needs.**
    """
    import egress
    from goal.manager import GoalManager, configure_ports
    configure_ports(area_record=egress.area_record, goal_record=egress.goal_record)
    return GoalManager


def templates():
    return reflect.resource_templates(_manager())


def list_(*, visibility="founder"):
    return reflect.resource_list(_manager(), visibility=visibility)


def read(uri: str, *, visibility="founder"):
    return reflect.read_uri(_manager(), uri, visibility=visibility)


def _areas():
    """The raw rows (still used by tests and aggregation). Ordering matches the read surface."""
    from goal.manager import _sorted_areas
    return _sorted_areas()


def _goals():
    from goal.manager import _sorted_goals
    return _sorted_goals()
