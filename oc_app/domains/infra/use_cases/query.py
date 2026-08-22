from ..models import InfraRepository


def query_infra(repository: InfraRepository, *, start: str | None = None, direction: str | None = None,
                follow: list[str] | None = None, depth: int | None = None, goal: str | None = None,
                subject: str | None = None) -> dict:
    if goal:
        if not subject: raise ValueError("goal requires subject")
        return repository.procedure_diff(goal, subject)
    edges = repository.edges()
    if start:
        if direction not in (None, "impact", "needs"): raise ValueError("direction must be impact or needs")
        return _traverse(edges, start, follow, depth or 2, direction or "impact")
    raw = repository.raw()
    counts = {name.title().rstrip("s"): {"scheme": scheme, "count": len(raw[name])} for name, scheme in
              (("machines", "machine"), ("hands", "hand"), ("components", "infra"))}
    counts["Expectation"] = {"scheme": None, "count": len(repository.expectations())}
    relations = {}
    for edge in edges: relations[edge["rel"]] = relations.get(edge["rel"], 0) + 1
    return {"types": counts, "edges": relations, "procedures": [{"name": item.get("name"), "title": item.get("title"), "subject_hint": item.get("subject_hint")} for item in repository.procedures()],
            "how_to": {"遍历": "infra_query(start='machine://core-host')", "怎么做": "infra_query(goal='onboard-http-mcp', subject='<短名>')"},
            "findings": repository.findings()}


def _traverse(edges: list[dict], start: str, follow: list[str] | None, depth: int, direction: str) -> dict:
    wanted, seen, frontier, hops = set(follow) if follow else None, {start}, [start], []
    for _ in range(max(1, int(depth))):
        next_frontier = []
        for edge in edges:
            if wanted and edge["rel"] not in wanted: continue
            here, there = (edge["dst"], edge["src"]) if direction == "impact" else (edge["src"], edge["dst"])
            if here in frontier and there not in seen:
                seen.add(there); next_frontier.append(there); hops.append({"from": here, "rel": edge["rel"], "to": there, "via": edge["via"]})
        if not next_frontier: break
        frontier = next_frontier
    return {"start": start, "direction": direction, "depth": depth, "follow": follow or "全部", "reached": sorted(seen - {start}), "hops": hops}
