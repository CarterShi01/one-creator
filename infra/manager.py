"""Operation interface for the Infra domain, and the `infra-manager` profile
definition.

    mutations: []             writes are the profile editing as-code directly,
                              deliberately without a contract
    @compile infra_query      the single agent-facing surface

One `@compile` rather than N `@read`s. The criterion: with a write port, reflect
into typed tools, because strong typing on the write path is what pays. With no
write port, a graph structure and many types, reflect into one query plus
queryable ontology metadata, because resident cost is what pays. Infra hits all
three: `mutations` is always empty, so typed tools' main value is zero here;
nearly all the value is in the *edges* ("what breaks if core-host dies" is a
four-hop traversal, and no set of pre-written methods covers every question); and
the type set is still growing.

So adding a node type costs zero resident context. Reflected as N `@read`s, this
one domain would flood L1, and "resident = O(domains)" would degrade to
O(types) inside a single domain.

Deliberately not generalized: the other citizens are high-frequency and have write
paths, where typed tools are right.

`infra/api.py` is still the public read boundary: it composes and validates across
all three tables plus team's engine closed set, which no single citizen can state.
"""
from domain import CitizenError, Manager, compile
from infra import api
from infra.model import Component, Expectation, Hand, Machine, Procedure


def _overview(edges):
    """What this domain holds: an L1 self-description of nouns and edges, not a list of
    verbs."""
    counts, rels = {}, {}
    for scheme, cls in (("machine", Machine), ("hand", Hand), ("infra", Component)):
        counts[cls.__name__] = {"scheme": scheme, "count": len(cls.rows())}
    counts[Expectation.__name__] = {"scheme": None, "count": len(Expectation.rows())}
    for edge in edges:
        rels[edge["rel"]] = rels.get(edge["rel"], 0) + 1
    return {
        "types": counts,
        "edges": rels,
        "procedures": [{"name": p["name"], "title": p["title"],
                        "subject_hint": p["subject_hint"]} for p in api.procedures()],
        "how_to": {
            "遍历": "infra_query(start='machine://core-host')",
            "怎么做": "infra_query(goal='onboard-http-mcp', subject='<短名>')",
        },
        # Current problems in the graph, returned alongside "what exists" to save a round trip.
        "findings": api.graph_findings(),
    }


def _traverse(edges, start, follow, depth, direction):
    """Walk `depth` hops from `start` along the edges. The direction must be explicit
    and must not be mixed.

    Never make this bidirectional. Two bidirectional hops reach the `runs_on` hub
    and bounce from there to every object in the system, so the answer becomes
    "everything", which is no answer. With directions mixed, any two points are
    connected within two hops and the traversal loses its meaning.

    The two directions answer two different questions, each one-way:

        impact  who points at me → what breaks if I die (the default, and the most
                asked)
        needs   who I point at   → what must exist for me to work
    """
    wanted = set(follow) if follow else None
    seen, frontier, hops = {start}, [start], []
    for _ in range(max(1, int(depth))):
        nxt = []
        for edge in edges:
            if wanted and edge["rel"] not in wanted:
                continue
            here, there = ((edge["dst"], edge["src"]) if direction == "impact"
                           else (edge["src"], edge["dst"]))
            if here in frontier and there not in seen:
                seen.add(there)
                nxt.append(there)
                hops.append({"from": here, "rel": edge["rel"], "to": there,
                             "via": edge["via"]})
        if not nxt:
            break
        frontier = nxt
    return {"start": start, "direction": direction, "depth": depth,
            "follow": follow or "全部",
            "reached": sorted(seen - {start}), "hops": hops}


class InfraManager(Manager, owns=[Machine, Hand, Component, Expectation, Procedure],
                   profile="infra-manager", domain="infra",
                   manifest={
                       "title": "Infra",
                       "summary": ("Machine、Hand 与 Component 的基础设施 as-code 声明域。"),
                       "truth_kind": "declaration-yaml",
                       "public_read_boundary": "infra/api.py",
                       "api_bindings": ["brain-mcp/app/architecture_api.py"],
                       "hand": "hermes",
                       "skills": ["infra-ops-lifecycle"],
                       # No `mutate`: claiming a mutation with no contract was the
                       #   repo's one place where the manifest lied.
                       "manager_note": (
                           "本域的写 = infra-manager profile 直编 as-code YAML,"
                           "刻意无 typed mutation(ADR 0104)。审计边界是 git commit"
                           "(带 author 与 diff),不是 mutation_contract;approval 边界是"
                           " commit review + ops.validate + CI。故 mutations 恒为空、"
                           "tasks 不含 mutate —— 这是被声明的选择,不是遗漏。"
                           "重开此裁决的三条判据见 ADR 0104 末节。"),
                       "ops": {
                           "validate": ["python3 infra/infra-ops/validate.py"],
                           "checkup": ["python3 infra/infra-ops/doctor.py"],
                           "materialize": ["python3 infra/infra-ops/gen-system-view.py"],
                           "activate": ["bash infra/infra-ops/up.sh"],
                       },
                       "profile_ask": {"enabled": True, "tasks": ["manage"]},
                       # `@compile` does not change truth, so it never enters the
                       # reflected `mutations[]` — but it really is on the hand
                       # surface. Without this slot the manifest would claim infra
                       # has zero tools, which is a lie.
                       "extra_l3_tools": ["infra_query"],
                   }):
    """OC's infrastructure declaration domain: nodes, execution seats, mechanisms,
    hardware and accounts, and the edges between them.

    Delivers: declaration changes, the `infra-ops/validate.py` report, and graph
    queries / procedure diffs. Does not build typed mutations (deliberately), does
    not touch runtime state, and does not change Docker build artifacts.
    """

    # ── @compile ─────────────────────────────────────────────────────────
    @compile()
    def infra_query(self, start: str | None = None, direction: str | None = None,
                    follow: list | None = None, depth: int | None = None,
                    goal: Procedure | None = None, subject: str | None = None) -> dict:
        """Query the infrastructure graph, or compute what a task is still missing. Infra's
        only tool.

        Three uses, dispatched by argument:

          1. no arguments → the type graph, edge list, procedure list and current
             problems: what this domain holds
          2. `start` → traverse from one object along the edges
             `direction="impact"` (default) who points at me → what breaks if I die
             `direction="needs"`            who I point at   → what must exist for
                                                               me to work
          3. `goal` + `subject` → what is still missing to do this thing: each gap
             with its reason, completed instances to copy from, and the hard gates

        `start` looks like `machine://<name>` / `hand://<name>` / `infra://<name>` /
        `capability://<name>`; `follow` is a list of edge names (omitted = all
        edges); `depth` defaults to 2. Valid `goal` values come from use 1's
        `procedures`.

        Directions must not be mixed: walking both, any two points connect within
        two hops through the `runs_on` hub and the traversal loses its meaning.

        The server joins, it does not judge: it assembles the material (gaps,
        neighbours, instances) and hands it over. Which procedure applies, or
        whether a new one is needed, is the model's job.
        """
        # The reflector coerces the string into a `Procedure` before calling, while
        # a direct Python call still passes a string. Accept both.
        goal_name = getattr(goal, "name", goal)
        if goal_name:
            if not subject:
                raise CitizenError(
                    "goal 要配 subject(这件事的短名,见规程的 subject_hint)")
            return api.procedure_diff(goal_name, subject)
        edges = api.edges()
        if start:
            if direction not in (None, "impact", "needs"):
                raise CitizenError(
                    "direction 只能是 impact(我挂了炸什么)或 needs(我需要什么)")
            return _traverse(edges, start, follow, depth or 2, direction or "impact")
        return _overview(edges)
