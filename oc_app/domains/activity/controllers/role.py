"""Activity controller: telemetry writes own server timestamps, not callers."""

from __future__ import annotations

from typing import Any

from contexture import Role, Tool

from ..use_cases import beat, dismiss, query, scan


def _repository(tool: Tool):
    return tool.channels.activity_repository


class BeatActivity(Tool):
    def __init__(self) -> None:
        super().__init__(name="activity-beat", description="Report one execution seat's current presence.")

    async def invoke(self, node_id: str, *, kind: str | None = None, driver: str | None = None,
                     executor: str | None = None, hand_ref: str | None = None,
                     machine_ref: str | None = None, projects: list[str] | None = None,
                     project: str | None = None, capacity: int | None = None,
                     active: int | None = None, health: str | None = None,
                     renew_errors: int | None = None, last_error: str | None = None) -> dict:
        node = beat(_repository(self), node_id, at=self.channels.activity_clock,
                    kind=kind, driver=driver, executor=executor, hand_ref=hand_ref,
                    machine_ref=machine_ref, projects=projects, project=project,
                    capacity=capacity, active=active, health=health,
                    renew_errors=renew_errors, last_error=last_error)
        return node.model_dump(mode="json")


class ScanActivity(Tool):
    def __init__(self) -> None:
        super().__init__(name="activity-scan", description="Replace one machine's observed session inventory.")

    async def invoke(self, machine: str, sightings: list[dict[str, Any]], *,
                     machine_ref: str | None = None) -> dict:
        value = scan(_repository(self), machine, sightings=sightings,
                     machine_ref=machine_ref, at=self.channels.activity_clock)
        return value.model_dump(mode="json")


class DismissActivityCandidate(Tool):
    def __init__(self) -> None:
        super().__init__(name="activity-dismiss", description="Persist a person's dismissal of observed candidate directories.")

    async def invoke(self, machine: str, entries: list[dict[str, Any]]) -> dict:
        value = dismiss(_repository(self), machine, entries, at=self.channels.activity_clock)
        return value.model_dump(mode="json")


class QueryActivity(Tool):
    def __init__(self) -> None:
        super().__init__(name="activity-query", description="Read Activity observations and their host-fact panorama.", read_only=True)

    async def invoke(self, *, view: str | None = None, kind: str | None = None,
                     machine: str | None = None) -> dict:
        return query(_repository(self), view=view, kind=kind, machine=machine,
                     at=self.channels.activity_clock,
                     panorama_facts=self.channels.activity_panorama_facts)


class ActivityRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="activity",
            description="Record observed seat presence and machine session inventory.",
            instructions="These are last-writer-wins telemetry observations. Server time is supplied by the host.",
            tools=[BeatActivity(), ScanActivity(), DismissActivityCandidate(), QueryActivity()],
        )
