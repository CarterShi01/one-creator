"""brain-mcp · architecture_api -- a read-only query surface over the system-wide
architecture and infrastructure map.

The first landing point for `/brain <natural language>` and the cockpit's action window:
it first asks "what is this, which axis does it belong to, where's the canon doc, who
owns it, where's the code," answers directly and dispatches if it recognizes the target,
and only falls back to the original path if it doesn't.

## Three verbs, in increasing specificity

    architecture_map()        what does this system consist of      -> the full six-axis map
    architecture_locate(x)    what is X / where does it belong / who owns it -> answers
                               all five of those questions in one call
    architecture_impact(x)    what has to change if X changes        -> a one-hop list
                               along the graph's edges

## Read-only, with no write surface (deliberately)

Changing the system means changing the corresponding declaration source instead: an axis
lives in `architecture/core/axes.yaml`, a citizen in `<citizen>/domain.yaml`, a concept in
its semantic card, canon in a design chapter. A writable full-system model would instantly
become a source of truth, which would make it a parent domain -- this repo has already
made that exact mistake three times (team absorbing whole-system capability, context
absorbing the domain protocol, capability ending up as a half-built skeleton).

This is a thin wrapper around `architecture/api.py` (the one and only read gate); this
module holds no model logic of its own.
"""

import _repo


def _api():
    return _repo.architecture_api()


def register(mcp, *, io, persona=None):
    """Register the three Architecture tools plus Infra's single graph query.

    The description text is unchanged, word for word -- a tool's description comes
    from its method's docstring, and that's exactly what the model reads. The
    original text was moved in its entirety into `architecture/manager.py` during
    migration; no second copy is kept here.

    This domain has zero write surface, and should never have one: a writable
    full-system model would instantly become a source of truth, making it a parent
    domain. That's also why there are no `inject`/`guard`/`on_error` hooks -- the
    full-system model is the same single view across all three surfaces; it's
    fundamentally a signpost, and contains nobody's private data.
    """
    import citizen_reflect as reflect
    from architecture.manager import ArchitectureManager
    from infra.manager import InfraManager

    registered = set(reflect.register_tools(mcp, ArchitectureManager, io=io))
    registered.update(reflect.register_tools(mcp, InfraManager, io=io))
    return registered
