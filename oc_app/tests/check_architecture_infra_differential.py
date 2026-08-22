"""Read-only host candidates retain the legacy Architecture/Infra contracts."""

from architecture import api as legacy_architecture
from infra import api as legacy_infra

from oc_app.domains.architecture.infrastructure import SystemModelRepository
from oc_app.domains.architecture.use_cases import impact, locate, map_architecture
from oc_app.domains.infra.infrastructure import InfraDeclarationRepository
from oc_app.domains.infra.use_cases import query_infra


def main() -> int:
    architecture = SystemModelRepository()
    assert map_architecture(architecture) == {"axes": legacy_architecture.map()}
    for query in ("axis.storage", "WorkItem", "storage"):
        assert locate(query, architecture) == legacy_architecture.locate(query)
        assert impact(query, architecture) == legacy_architecture.impact(query)
    infra = InfraDeclarationRepository()
    assert query_infra(infra) == {
        "types": {name: {"scheme": scheme, "count": len(rows)} for name, scheme, rows in (("Machine", "machine", legacy_infra.machines()), ("Hand", "hand", legacy_infra.hands()), ("Component", "infra", legacy_infra.components()), ("Expectation", None, legacy_infra.expectations()))},
        "edges": _edge_counts(legacy_infra.edges()),
        "procedures": [{"name": row["name"], "title": row["title"], "subject_hint": row["subject_hint"]} for row in legacy_infra.procedures()],
        "how_to": {"遍历": "infra_query(start='machine://core-host')", "怎么做": "infra_query(goal='onboard-http-mcp', subject='<短名>')"},
        "findings": legacy_infra.graph_findings(),
    }
    edges = legacy_infra.edges()
    if edges:
        start = edges[0]["src"]
        assert query_infra(infra, start=start, direction="needs", depth=2) == _legacy_traverse(edges, start, None, 2, "needs")
    print("oc_app Architecture/Infra: legacy-equivalent read contracts pass")
    return 0


def _edge_counts(edges):
    counts = {}
    for edge in edges:
        counts[edge["rel"]] = counts.get(edge["rel"], 0) + 1
    return counts


def _legacy_traverse(edges, start, follow, depth, direction):
    wanted, seen, frontier, hops = set(follow) if follow else None, {start}, [start], []
    for _ in range(max(1, int(depth))):
        nxt = []
        for edge in edges:
            if wanted and edge["rel"] not in wanted:
                continue
            here, there = (edge["dst"], edge["src"]) if direction == "impact" else (edge["src"], edge["dst"])
            if here in frontier and there not in seen:
                seen.add(there); nxt.append(there); hops.append({"from": here, "rel": edge["rel"], "to": there, "via": edge["via"]})
        if not nxt:
            break
        frontier = nxt
    return {"start": start, "direction": direction, "depth": depth, "follow": follow or "全部", "reached": sorted(seen - {start}), "hops": hops}


if __name__ == "__main__":
    raise SystemExit(main())
