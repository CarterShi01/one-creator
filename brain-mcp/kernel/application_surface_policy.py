"""Brain-owned application operations that compose typed Domain operations.

These are not Domain truth operations themselves.  They are deliberate runtime
facades where one wire verb coordinates multiple typed methods or runtime state.
Keeping them here prevents a Brain binding from leaking back into DomainDefinition.
"""

APPLICATION_MUTATIONS = {
    "team_upsert": {
        "domain": "team", "kind": "scoped-upsert", "publication": "public",
        "writes": ["team/core/roster.yaml", "team/core/catalog.yaml"],
        "approval": "explicit-human-confirmation",
        "validators": ["python3 team/team-ops/validate.py"],
        "implemented_by": "brain-mcp/app/declare_api.py",
    },
    "workitem_ledger": {
        "domain": "workitem", "kind": "append-audit", "publication": "hidden",
        "writes": ["storage://oc.object-db#workitem"],
        "approval": "writer-has-workitem-scope",
        "validators": ["uv run python -m oc_app.tests.check_workitem_contract"],
        "implemented_by": "brain-mcp/domains/work/workitem_api.py",
    },
    "workitem_abandon": {
        "domain": "workitem", "kind": "converge-plan", "publication": "public",
        "writes": ["storage://oc.object-db#workitem"],
        "approval": "explicit-human-confirmation",
        "validators": ["uv run python -m oc_app.tests.check_workitem_contract"],
        "implemented_by": "brain-mcp/domains/work/workitem_api.py",
    },
    "project_intent_link": {
        "domain": "project-intent", "kind": "typed-link-update", "publication": "public",
        "writes": ["storage://oc.object-db#project_intent_node"],
        "approval": "explicit-human-confirmation",
        "validators": ["uv run python -m oc_app.tests.check_project_intent_domain"],
        "implemented_by": "brain-mcp/app/project_intent_api.py",
    },
}


__all__ = ["APPLICATION_MUTATIONS"]
