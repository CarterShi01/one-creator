"""Native Architecture/Infra contracts after the legacy roots were retired.

The former differential oracle was the top-level ``architecture/`` and
``infra/`` packages.  Those roots have been removed, so this test pins the
public output invariants directly instead of keeping a dead implementation
alive merely to compare it.
"""

from oc_app.modules.architecture.adapters import JsonSystemModelSource
from oc_app.modules.architecture.application import ArchitectureApplication
from oc_app.modules.infra.adapters import InfraDeclarationRepository
from oc_app.modules.infra.application import InfraApplication


def main() -> int:
    architecture = ArchitectureApplication(JsonSystemModelSource())
    mapped = architecture.map()
    assert mapped["axes"] and all(str(row.get("id") or "").startswith("axis.") for row in mapped["axes"])
    for query in ("axis.storage", "WorkItem", "storage"):
        assert architecture.locate(query)["found"]
        assert architecture.impact(query)["found"]
    repository = InfraDeclarationRepository()
    infra = InfraApplication(repository)
    overview = infra.query()
    assert set(overview) == {"types", "edges", "procedures", "how_to", "findings"}
    assert {"Machine", "Hand", "Component", "Expectation"} <= set(overview["types"])
    edges = repository.edges()
    if edges:
        start = edges[0]["src"]
        traversal = infra.query(start=start, direction="needs", depth=2)
        assert traversal["start"] == start and traversal["direction"] == "needs"
        assert traversal["depth"] == 2 and isinstance(traversal["hops"], list)
    print("oc_app Architecture/Infra: native read contracts pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
