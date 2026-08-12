"""The `team://` resource surface -- reduced entirely to a delegation onto reflection.

This used to be a hand-written module with its own URI branches for `templates()` / `list_()` /
`read()`. It now contains not a single line of business logic: everything forwards to `reflect` +
`TeamManager`, and the actual source of truth lives on `team/manager.py`'s `@read` decorators.

## Why this module still exists instead of being deleted

Four consumers still depend on it through the module interface:

    server.py:162                       context://index's aggregation (extra_resource_modules)
    tests/selftest_context_resources     same
    tests/selftest_disclosure_resources  calls read() directly and runs it against a fixture
    app/team_resources_api.py            the registration entry point

Changing those four call sites to consume `TeamManager` directly is a separate piece of work (the
context aggregation's provider protocol needs to grow a "sourced from a Manager" shape first). The
invariant that matters -- exactly one implementation -- is already satisfied by delegating.

## Why the port injection lives here, for reasons that parallel goal's but aren't identical

goal only needs to inject `egress` (the cross-cutting security boundary). team also needs to inject
read-surface logic: project narrowing, selector narrowing, routing-surface rendering, and candidate
resource matching -- all of which live in `domains/team/{team_tools,routing}.py`.

That isn't unfinished migration, it's where those pieces genuinely belong: `routing_surface` renders
the A2A routing surface, and `project_resource_candidates` has to reconcile against `usage`, which is
runtime evidence (declared tier and measured usage must never cross-contaminate). The declaration
layer is only allowed stdlib+yaml+domain, and has no business knowing about runtime state. So these
are permanent ports, not a temporary stopgap.

## The machine-enforced guarantee of a single implementation

`domain/ops/selftest_domain_kernel.py` asserts the provider contains no URI literals -- if anyone ever
slips a "temporary" implementation back in here, it goes red immediately.
"""
from __future__ import annotations

import resource_contract as RESOURCE
import citizen_reflect as reflect
import routing as ROUTING
import team_tools as TEAM

ResourceNotFound = RESOURCE.ResourceNotFound


def _manager():
    """Gets the TeamManager, and along the way makes sure the read-surface ports are injected
    (idempotent -- repeat calls cost nothing).

    Injecting here, rather than only in `wiring.wire()`: this module is the brain-mcp-side adapter,
    with `team_tools`/`routing` right at hand, while its own callers (context aggregation, two
    selftests) aren't guaranteed to have gone through the composition root first.

    The direction is still correct: brain-mcp does the injecting, the declaration layer only
    declares what it needs.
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
