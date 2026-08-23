"""Infra responsibility boundary.

``InfraRole`` is resolved lazily, for the reason ``oc_app/__init__.py`` gives one
level up: importing a narrow slice must not drag in everything else.  Here the
slice is the declaration reader, and the everything else is Contexture.

That matters operationally, not just aesthetically.  `infra/governance/doctor.py`
runs from the host crontab, outside the container, and reads this declaration to
know what to probe.  An eager ``from .controllers.role import InfraRole`` would
put the whole controller framework between a cron job and a YAML file.
"""

__all__ = ["InfraRole"]


def __getattr__(name: str):
    if name == "InfraRole":
        from .controllers.role import InfraRole
        return InfraRole
    raise AttributeError(name)
