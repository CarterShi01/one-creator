from collections.abc import Callable
from dataclasses import dataclass
import json
import logging

from ..api import ActivityActor
from ..domain import beat, dismiss, query, scan, schedulable
from .ports import ActivityPolicy, ActivityRepository


@dataclass(slots=True)
class ActivityApplication:
    repository: ActivityRepository
    policy: ActivityPolicy
    actor: Callable[[], ActivityActor]
    clock: Callable[[], str]
    panorama_facts: Callable[[], dict] | dict | None = None
    runtime_projection: object | None = None
    inventory_source: str = "activity"

    def beat(self, node_id: str, **changes) -> dict:
        self.actor()
        machine_ref = changes.get("machine_ref")
        if machine_ref is None:
            existing = self.repository.node(node_id)
            machine_ref = existing.machine_ref if existing is not None else None
        self._reject_linked_runtime_write(machine_ref)
        return beat(self.repository, node_id, at=self.clock, **changes).model_dump(mode="json")

    def scan(self, machine: str, sightings: list[dict], machine_ref: str | None = None) -> dict:
        self.actor()
        self._reject_linked_runtime_write(machine_ref or f"machine://{machine}")
        return scan(self.repository, machine, sightings=sightings, machine_ref=machine_ref,
                    at=self.clock, policy_document=self.policy.document()).model_dump(mode="json")

    def dismiss(self, machine: str, entries: list[dict]) -> dict:
        self.actor()
        return dismiss(self.repository, machine, entries, at=self.clock).model_dump(mode="json")

    def query(self, *, view: str | None = None, kind: str | None = None,
              machine: str | None = None) -> dict:
        self.actor()
        if self.inventory_source == "activity":
            return self._query(self.repository, view=view, kind=kind, machine=machine)
        if self.runtime_projection is None:
            raise RuntimeError("Runtime Activity projection is not configured")
        legacy_nodes, legacy_machines = self.repository.nodes(), self.repository.machines()
        snapshot = self.runtime_projection.snapshot(legacy_nodes, legacy_machines)
        if self.inventory_source == "shadow":
            result = self._query(self.repository, view=view, kind=kind, machine=machine)
            diff = self.runtime_projection.shadow_diff(legacy_nodes, snapshot)
            logging.getLogger(__name__).info(
                "runtime_inventory_shadow %s", json.dumps(diff, sort_keys=True)
            )
            result["runtime_shadow"] = diff
            return result
        projected = _ProjectedRepository(list(snapshot.nodes), list(snapshot.legacy_machines))
        facts = self._panorama_facts(snapshot.sessions) if view == "panorama" else self.panorama_facts
        result = query(
            projected, view=view, kind=kind, machine=machine, at=self.clock,
            panorama_facts=facts, policy_document=self.policy.document(),
        )
        self._annotate_runtime(result, snapshot)
        if view == "candidates":
            result["candidates"].extend(
                row for row in snapshot.sessions if not row.get("managed")
            )
        if view == "projects":
            result["projects"] = _merge_runtime_projects(
                result["projects"], snapshot.sessions
            )
        result.update({
            "source": "omnigent+legacy-probe",
            "availability": snapshot.availability,
            "observed_at": snapshot.observed_at,
            "linked_machine_refs": list(snapshot.linked_machine_refs),
        })
        if snapshot.detail:
            result["detail"] = snapshot.detail
        return result

    def schedulable(self) -> list[dict]:
        if self.inventory_source in {"shadow", "activity"}:
            return schedulable(self.repository.nodes(), now=self.clock(),
                               policy_document=self.policy.document())
        if self.runtime_projection is None:
            return []
        snapshot = self.runtime_projection.snapshot(
            self.repository.nodes(), self.repository.machines()
        )
        rows = schedulable(
            list(snapshot.nodes), now=self.clock(), policy_document=self.policy.document()
        )
        available = []
        for row in rows:
            provenance = snapshot.node_sources.get(row["node_id"], {})
            row.update(provenance)
            if (provenance.get("source") == "omnigent"
                    and provenance.get("availability") != "available"):
                continue
            available.append(row)
        return available

    def _query(self, repository, *, view, kind, machine) -> dict:
        return query(
            repository, view=view, kind=kind, machine=machine, at=self.clock,
            panorama_facts=self.panorama_facts,
            policy_document=self.policy.document(),
        )

    def _reject_linked_runtime_write(self, machine_ref: object) -> None:
        if (self.inventory_source == "omnigent" and self.runtime_projection is not None
                and str(machine_ref or "") in self.runtime_projection.linked_machine_refs()):
            raise ValueError(
                "linked Omnigent Host runtime truth is read-only in Activity"
            )

    def _panorama_facts(self, sessions: tuple[dict, ...]) -> dict:
        if self.panorama_facts is None:
            raise RuntimeError("Activity panorama requires the host activity_panorama_facts channel")
        facts = self.panorama_facts() if callable(self.panorama_facts) else self.panorama_facts
        if not isinstance(facts, dict):
            raise ValueError("Activity panorama facts must be a mapping")
        work = list(facts.get("work") or ())
        def role_name(value: object) -> str | None:
            text = str(value or "")
            for prefix in ("agent://", "role://"):
                if text.startswith(prefix):
                    text = text.removeprefix(prefix)
                    break
            return text or None

        work.extend({
            "node_id": row.get("node_id"), "card_ref": row.get("card_ref"),
            "project": str(row.get("project_ref") or "").removeprefix("project://") or None,
            "workitem_ref": row.get("workitem_ref"),
            # agent:// is canonical. role:// remains a read-only compatibility
            # alias for bindings written before Runtime Role validation.
            "role": role_name(row.get("role_ref")),
        } for row in sessions if row.get("managed"))
        return {**facts, "work": work}

    @staticmethod
    def _annotate_runtime(result: dict, snapshot) -> None:
        groups = []
        if isinstance(result.get("presence"), list):
            groups.append(result["presence"])
        if isinstance(result.get("seats"), list):
            groups.append(result["seats"])
        for rows in groups:
            for row in rows:
                provenance = snapshot.node_sources.get(str(row.get("node_id") or ""))
                if provenance:
                    row.update(provenance)
                    if provenance.get("availability") != "available":
                        row["known"] = False
                        row["freshness"] = "unknown"


@dataclass(slots=True)
class _ProjectedRepository:
    projected_nodes: list
    projected_machines: list

    def nodes(self):
        return list(self.projected_nodes)

    def machines(self):
        return list(self.projected_machines)


def _merge_runtime_projects(legacy: list[dict], sessions: tuple[dict, ...]) -> list[dict]:
    merged = {str(row.get("project") or ""): dict(row) for row in legacy}
    for row in sessions:
        project = str(row.get("project_ref") or "").removeprefix("project://")
        if not project:
            continue
        current = merged.setdefault(project, {
            "project": project, "sessions": 0, "turns": None,
            "machines": set(), "last_at": "", "source": "omnigent",
        })
        current["sessions"] = int(current.get("sessions") or 0) + 1
        machines = current.get("machines")
        if not isinstance(machines, set):
            machines = set(machines or ())
        machines.add(row.get("machine_ref"))
        current["machines"] = machines
        current["last_at"] = max(str(current.get("last_at") or ""),
                                 str(row.get("observed_at") or ""))
    values = []
    for row in merged.values():
        value = dict(row)
        if isinstance(value.get("machines"), set):
            value["machines"] = sorted(item for item in value["machines"] if item)
        values.append(value)
    return sorted(values, key=lambda row: str(row.get("last_at") or ""), reverse=True)


__all__ = ["ActivityApplication"]
