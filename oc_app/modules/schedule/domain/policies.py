"""Authorization rules for unattended scheduled work."""

from dataclasses import dataclass

from oc_app.kernel.permissions import require_permission


@dataclass(frozen=True, slots=True)
class ScheduleActor:
    principal_id: str
    founder: bool = False
    permissions: frozenset[str] = frozenset()


def require_schedule(actor: ScheduleActor) -> str:
    require_permission(actor.permissions, "schedule.manage")
    return actor.principal_id


def require_owner(actor: ScheduleActor, owner: str | None) -> str:
    principal = require_schedule(actor)
    if owner is None or owner != principal:
        raise KeyError("schedule job not found")
    return principal


__all__ = ["ScheduleActor", "require_schedule", "require_owner"]
