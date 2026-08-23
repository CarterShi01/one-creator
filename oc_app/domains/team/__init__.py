"""Team: who does the work, what each of them knows, and what they can reach.

`Team` is the domain's root Role. Its children are the declared profiles —
one class per business identity, under `profiles/` — plus `ops`, the branch
that maintains the declaration itself.

Loaded lazily so that a consumer wanting only the roster metadata
(`profiles.placements()`) does not pull in the Contexture runtime.
"""

__all__ = ["Team", "TeamRole"]


def __getattr__(name: str):
    if name == "Team":
        from .team import Team
        return Team
    if name == "TeamRole":
        # The flat pre-refactor root. Still constructible for the two legacy
        # controller tests; no longer registered by the application.
        from .controllers import TeamRole
        return TeamRole
    raise AttributeError(name)
