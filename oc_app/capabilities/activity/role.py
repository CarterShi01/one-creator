from typing import Any

from contexture import Role, Tool

from ..system_status import ManagedUnitStatus


class BeatActivity(Tool):
    def __init__(self):
        super().__init__(name="activity-beat", description="Report one execution seat's current presence.")
    async def invoke(self, node_id: str, *, kind: str | None = None, driver: str | None = None,
                     executor: str | None = None, hand_ref: str | None = None,
                     machine_ref: str | None = None, projects: list[str] | None = None,
                     project: str | None = None, capacity: int | None = None,
                     active: int | None = None, health: str | None = None,
                     renew_errors: int | None = None, last_error: str | None = None):
        return self.channels.activity_api.beat(
            node_id, kind=kind, driver=driver, executor=executor, hand_ref=hand_ref,
            machine_ref=machine_ref, projects=projects, project=project, capacity=capacity,
            active=active, health=health, renew_errors=renew_errors, last_error=last_error,
        )


class ScanActivity(Tool):
    def __init__(self):
        super().__init__(name="activity-scan", description="Replace one machine's observed session inventory.")
    async def invoke(self, machine: str, sightings: list[dict[str, Any]], *,
                     machine_ref: str | None = None):
        return self.channels.activity_api.scan(machine, sightings, machine_ref)


class DismissActivityCandidate(Tool):
    def __init__(self):
        super().__init__(name="activity-dismiss", description="Persist a person's dismissal of observed candidate directories.")
    async def invoke(self, machine: str, entries: list[dict[str, Any]]):
        return self.channels.activity_api.dismiss(machine, entries)


class QueryActivity(Tool):
    def __init__(self):
        super().__init__(name="activity-query", description="Read Activity observations and their host-fact panorama.", read_only=True)
    async def invoke(self, *, view: str | None = None, kind: str | None = None,
                     machine: str | None = None):
        return self.channels.activity_api.query(view=view, kind=kind, machine=machine)


class ActivityRole(Role):
    def __init__(self):
        super().__init__(
            name="activity",
            description="Record observed seat presence and machine session inventory.",
            instructions="Observations are replaceable telemetry; host time and policy are application-owned.",
            tools=[BeatActivity(), ScanActivity(), DismissActivityCandidate(), QueryActivity(),
                   ManagedUnitStatus("activity", name="probe-status")],
        )


__all__ = ["ActivityRole"]
