"""brain-mcp · architecture_api — the query surface (read-only) for the system's overall map and
its infrastructure graph.

The first stop for `/brain <natural language>` and the cockpit's action window: it asks "what is
this, which axis does it belong to, where's its canon, who owns it, where's the code" first, and if
it recognizes the answer it responds and dispatches directly; only when it doesn't recognize
something does it fall back to the older path.

## Three verbs, in increasing specificity

    architecture_map()        what does this system consist of        -> the six-axis overview
    architecture_locate(x)    what is X / whose axis / who owns it     -> answers 5 questions at once
    architecture_impact(x)    what has to change if X changes          -> a one-hop walk along the edges

## Read-only, no write surface (deliberately)

Changing the system means editing the actual declaration source: an axis lives in
`architecture/core/axes.yaml`, a citizen in `<citizen>/domain.yaml`, a concept in a semantic card, a
canon in a design chapter. A writable overview model would instantly become a source of truth in its
own right, which makes it a god-domain -- this repo has already made that exact mistake three times
(team absorbing whole-system capability, context absorbing the domain protocol, capability ending up
with half a skeleton of its own).

A thin wrapper around `architecture/api.py` (the one and only read door); this module holds no model
logic of its own.
"""

import _repo


def _api():
    return _repo.architecture_api()


def register(mcp, *, io, persona=None):
    """Registers the three Architecture tools plus the single Infra graph query.

    The description text is preserved verbatim -- a tool's description text comes straight from its
    method docstring, and that's exactly what the model reads. The original text was moved in full
    into `architecture/manager.py` during migration, and no second copy is kept here.

    This domain has zero write surface, and should never gain one: a writable overview model would
    instantly become a source of truth in its own right, which makes it a god-domain. That's why
    there are no `inject`/`guard`/`on_error` hooks here -- the overview model is identical across all
    three surfaces, since it's nothing more than a signpost and carries no one's private data.
    """
    import citizen_reflect as reflect
    from architecture.manager import ArchitectureManager
    from infra.manager import InfraManager

    registered = set(reflect.register_tools(mcp, ArchitectureManager, io=io))
    registered.update(reflect.register_tools(mcp, InfraManager, io=io))
    return registered
