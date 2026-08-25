"""Authorization rules for unattended scheduled work."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ScheduleActor:
    principal_id: str
    founder: bool = False


def require_founder(actor: ScheduleActor) -> str:
    if not actor.founder:
        raise PermissionError("founder role is required for Schedule")
    return actor.principal_id


def require_owner(actor: ScheduleActor, owner: str | None) -> str:
    principal = require_founder(actor)
    if owner != principal:
        # Unknown and foreign jobs deliberately have the same result.
        raise KeyError("schedule job not found")
    return principal


__all__ = ["ScheduleActor", "require_founder", "require_owner"]
