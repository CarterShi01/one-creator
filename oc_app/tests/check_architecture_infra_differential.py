"""Native Architecture/Infra contracts after the legacy roots were retired.

The former differential oracle was the top-level ``architecture/`` and
``infra/`` packages.  Those roots have been removed, so this test pins the
public output invariants directly instead of keeping a dead implementation
alive merely to compare it.
"""

from oc_app.domains.architecture.infrastructure import SystemModelRepository
from oc_app.domains.architecture.use_cases import impact, locate, map_architecture
from oc_app.domains.infra.infrastructure import InfraDeclarationRepository
from oc_app.domains.infra.use_cases import query_infra


def main() -> int:
    architecture = SystemModelRepository()
    mapped = map_architecture(architecture)
    assert mapped["axes"] and all(str(row.get("id") or "").startswith("axis.") for row in mapped["axes"])
    for query in ("axis.storage", "WorkItem", "storage"):
        assert locate(query, architecture)["found"]
        assert impact(query, architecture)["found"]
    infra = InfraDeclarationRepository()
    overview = query_infra(infra)
    assert set(overview) == {"types", "edges", "procedures", "how_to", "findings"}
    assert {"Machine", "Hand", "Component", "Expectation"} <= set(overview["types"])
    edges = infra.edges()
    if edges:
        start = edges[0]["src"]
        traversal = query_infra(infra, start=start, direction="needs", depth=2)
        assert traversal["start"] == start and traversal["direction"] == "needs"
        assert traversal["depth"] == 2 and isinstance(traversal["hops"], list)
    print("oc_app Architecture/Infra: native read contracts pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
