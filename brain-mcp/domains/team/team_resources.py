"""The `team://` resource surface -- **now fully delegated to reflection**.

This used to be hand-written, with one URI branch each in `templates()` / `list_()` /
`read()`. It now contains zero lines of business logic: everything forwards to `reflect` +
`TeamManager`, and the real source of truth lives on the `@read` decorators in
`team/manager.py`.

## Why this module still exists instead of being deleted

Four consumers still use it through the module interface:

    server.py:162                       context://index's aggregation (extra_resource_modules)
    tests/selftest_context_resources     same as above
    tests/selftest_disclosure_resources  calls read() directly, driven by a fixture
    app/team_resources_api.py            the registration entry point

Changing those four call sites to consume `TeamManager` directly is a separate piece of
work (the context aggregation's provider protocol needs to grow a "comes from a Manager"
shape first). The invariant that matters -- "there is only one implementation" -- is
already satisfied by delegation.

## Port injection lives here, for a related but distinct reason from goal's

goal only needs `egress` injected (the cross-cutting security boundary). team also needs
**read-surface logic** injected: project narrowing, selector narrowing, routing-surface
rendering, and candidate-resource matching -- all of which live in
`domains/team/{team_tools,routing}.py`.

That isn't "not yet migrated" -- those pieces genuinely belong in brain-mcp:
`routing_surface` renders the A2A routing surface, and `project_resource_candidates` has
to match against `usage`, which is runtime evidence (declared tier and measured usage must
never cross-contaminate). The declaration layer is only allowed to depend on
stdlib+yaml+domain, and shouldn't know about runtime state at all. **So these are
long-term ports, not a transitional stopgap.**

## A machine-enforced guarantee of a single implementation

`domain/ops/selftest_domain_kernel.py` asserts that the provider contains no URI
literals -- if anyone ever slips a "temporary" implementation back in here, that
assertion goes red immediately.
"""
from __future__ import annotations

import resource_contract as RESOURCE
import citizen_reflect as reflect
import routing as ROUTING
import team_tools as TEAM

ResourceNotFound = RESOURCE.ResourceNotFound


def _manager():
    """Get the TeamManager, and while doing so make sure the read-surface ports are
    injected (idempotent -- repeat calls cost nothing).

    Injecting here rather than solely in `wiring.wire()`: this module is the
    brain-mcp-side adapter, with `team_tools`/`routing` right at hand, whereas its
    callers (context aggregation, two selftests) don't necessarily go through the
    composition root.

    The direction is still correct: **brain-mcp does the injecting; the declaration
    layer only declares what it needs.**
    """
    from team.manager import TeamManager, configure_ports
    configure_ports(roster_query=TEAM.roster_query,
                    project_roster=TEAM.project_roster,
                    scoped_roster=TEAM.scoped_roster,
                    routing_surface=ROUTING.routing_surface,
                    resource_candidates=TEAM.project_resource_candidates)
    return TeamManager


def templates():
    return reflect.resource_templates(_manager())


def list_(*, visibility="founder"):
    return reflect.resource_list(_manager(), visibility=visibility)


def read(uri: str, *, visibility="founder"):
    return reflect.read_uri(_manager(), uri, visibility=visibility)
