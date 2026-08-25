"""The closed, typed Infra declaration graph."""

from pydantic import BaseModel, ConfigDict, model_validator

from .assurance import Expectation, KnownGap
from .procedures import Procedure
from .topology import Component, HandSeat, InfraValue, Machine


class InfraEdge(InfraValue):
    src: str
    rel: str
    dst: str
    via: str


class InfraGraph(BaseModel):
    model_config = ConfigDict(frozen=True)

    machines: tuple[Machine, ...]
    hand_seats: tuple[HandSeat, ...]
    components: tuple[Component, ...]
    expectations: tuple[Expectation, ...]
    procedures: tuple[Procedure, ...]
    edges: tuple[InfraEdge, ...]
    findings: tuple[str, ...] = ()
    known_gaps: tuple[KnownGap, ...] = ()

    @model_validator(mode="after")
    def references_are_closed(self) -> "InfraGraph":
        refs = [node.ref for node in (*self.machines, *self.hand_seats, *self.components)]
        if len(refs) != len(set(refs)):
            raise ValueError("Infra node refs must be globally unique")
        known = set(refs)
        for seat in self.hand_seats:
            if seat.machine_ref not in known:
                raise ValueError(f"{seat.ref} references unknown Machine {seat.machine_ref}")
        for expectation in self.expectations:
            if expectation.asserts not in known:
                raise ValueError(f"expectation {expectation.name} asserts unknown object")
        for component in self.components:
            for dependency in component.depends_on_refs:
                if dependency not in known:
                    raise ValueError(f"{component.ref} references unknown Component {dependency}")
        return self

    @classmethod
    def build(cls, *, raw: dict, expectations: list[dict], procedures: list[dict],
              edges: list[dict], findings: list[str], known_gaps: list[dict]) -> "InfraGraph":
        return cls(
            machines=tuple(Machine.model_validate(row) for row in raw.get("machines", ())),
            hand_seats=tuple(HandSeat.model_validate(row) for row in raw.get("hands", ())),
            components=tuple(Component.model_validate(row) for row in raw.get("components", ())),
            expectations=tuple(Expectation.model_validate(row) for row in expectations),
            procedures=tuple(Procedure.model_validate(row) for row in procedures),
            edges=tuple(InfraEdge.model_validate(row) for row in edges),
            findings=tuple(findings),
            known_gaps=tuple(KnownGap.model_validate(row) for row in known_gaps),
        )

    def traverse(self, start: str, *, direction: str = "impact",
                 follow: list[str] | None = None, depth: int = 2) -> dict:
        if direction not in {"impact", "needs"}:
            raise ValueError("direction must be impact or needs")
        wanted, seen, frontier, hops = set(follow) if follow else None, {start}, [start], []
        for _ in range(max(1, int(depth))):
            next_frontier = []
            for edge in self.edges:
                if wanted and edge.rel not in wanted:
                    continue
                here, there = ((edge.dst, edge.src) if direction == "impact"
                               else (edge.src, edge.dst))
                if here in frontier and there not in seen:
                    seen.add(there); next_frontier.append(there)
                    hops.append({"from": here, "rel": edge.rel, "to": there, "via": edge.via})
            if not next_frontier:
                break
            frontier = next_frontier
        return {"start": start, "direction": direction, "depth": depth,
                "follow": follow or "全部", "reached": sorted(seen - {start}), "hops": hops}

    def overview(self) -> dict:
        types = {
            "Machine": {"scheme": "machine", "count": len(self.machines)},
            "Hand": {"scheme": "hand", "count": len(self.hand_seats)},
            "Component": {"scheme": "infra", "count": len(self.components)},
            "Expectation": {"scheme": None, "count": len(self.expectations)},
        }
        relations: dict[str, int] = {}
        for edge in self.edges:
            relations[edge.rel] = relations.get(edge.rel, 0) + 1
        return {
            "types": types, "edges": relations,
            "procedures": [{"name": row.name, "title": row.title,
                            "subject_hint": row.subject_hint} for row in self.procedures],
            "how_to": {"遍历": "infra_query(start='machine://core-host')",
                       "怎么做": "infra_query(goal='onboard-http-mcp', subject='<短名>')"},
            "findings": list(self.findings),
        }

    def procedure_diff(self, name: str, *, subject: str,
                       capabilities: dict[str, dict[str, str]]) -> dict:
        procedure = next((item for item in self.procedures if item.name == name), None)
        if procedure is None:
            raise KeyError(name)
        return procedure.diff(
            subject=subject,
            components={item.name: item.model_dump() for item in self.components},
            capabilities=capabilities,
            expectations={item.asserts for item in self.expectations},
            edges={(item.src, item.rel, item.dst) for item in self.edges},
        )


__all__ = ["InfraEdge", "InfraGraph"]
