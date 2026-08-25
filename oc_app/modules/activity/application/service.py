from collections.abc import Callable
from dataclasses import dataclass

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

    def beat(self, node_id: str, **changes) -> dict:
        self.actor()
        return beat(self.repository, node_id, at=self.clock, **changes).model_dump(mode="json")

    def scan(self, machine: str, sightings: list[dict], machine_ref: str | None = None) -> dict:
        self.actor()
        return scan(self.repository, machine, sightings=sightings, machine_ref=machine_ref,
                    at=self.clock, policy_document=self.policy.document()).model_dump(mode="json")

    def dismiss(self, machine: str, entries: list[dict]) -> dict:
        self.actor()
        return dismiss(self.repository, machine, entries, at=self.clock).model_dump(mode="json")

    def query(self, *, view: str | None = None, kind: str | None = None,
              machine: str | None = None) -> dict:
        self.actor()
        return query(self.repository, view=view, kind=kind, machine=machine, at=self.clock,
                     panorama_facts=self.panorama_facts,
                     policy_document=self.policy.document())

    def schedulable(self) -> list[dict]:
        return schedulable(self.repository.nodes(), now=self.clock(),
                           policy_document=self.policy.document())


__all__ = ["ActivityApplication"]
