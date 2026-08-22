"""Metadata-only projection over the Project Intent graph (ADR 0109).

Snapshot discipline is the same as memory/notebook/desk: index only. Node
bodies never leave the private host through this path -- they go through the
on-demand read endpoint, one node at a time, exactly like notebook bodies.

⚠️ Every project is passed through `project_intent_api._guard` before its
graph is queried through ``oc_app_bridge``. That guard is the single
enforcement point for "may this principal see this project at all" under
multi-user. The MCP tool path gets it from
`reflect.register_tools(..., guard=_guard)`; this adapter reaches past that
tool layer, so it applies the guard itself before using the migrated query.
"""

import _repo
import egress as W


def index(principal=None):
    """Per-project intent graph index, keyed by project slug.

    A project whose graph cannot be read is **omitted**, never emitted as an
    empty graph: a missing key means "unreachable" and an empty `nodes` list
    means "the authority confirms there are none". Collapsing the two would
    render an unbound store as "this project has no intent at all", which is
    the same class of lie as reporting an unwired board as zero cards.
    """
    _repo.ensure_brain_mcp()
    import projects_registry as projects
    import surface as SURFACE
    import project_intent_api as API
    import oc_app_bridge

    owner = str(principal or "founder").strip().lower()
    declarations = projects.declarations()
    founder = owner in SURFACE.cockpit_principals()
    slugs = (tuple(sorted(declarations)) if founder
             else tuple(projects.projects_for_member(owner)))

    out = {}
    for slug in slugs:
        try:
            # scope first, then read -- see the module docstring
            API._guard("project_intent_query", {"project": slug})
            # The scope decision stays at this host boundary, but graph
            # projection itself is already cut over to oc_app.
            graph = oc_app_bridge.project_intent_query(slug, depth=8)
        except API.ProjectIntentScopeDenied:
            # out of scope: this project must not exist for this principal.
            # Omitting the key makes it indistinguishable from "unreachable",
            # which is deliberate -- a probe learns nothing from the shape.
            continue
        except Exception:  # noqa: BLE001
            # one project failing must not take down the whole snapshot; an
            # unbound $OC_PROJECT_INTENT_STORE lands here for every project,
            # and `{}` is the honest answer for that state
            continue
        out[slug] = W.project_intent_snapshot(graph)
    return out
