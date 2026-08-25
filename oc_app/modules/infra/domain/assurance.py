"""Declared observability expectations and acknowledged gaps."""

from typing import Literal

from pydantic import Field

from .topology import InfraValue


class Probe(InfraValue):
    """A probe recipe, not a live observation or an executable deployment step."""

    kind: Literal[
        "container", "host-cron", "gateway", "backup-age", "port", "path",
        "cmd", "storage",
    ]
    args: tuple[str, ...] = ()
    timeout_s: int | None = Field(default=None, gt=0)


class Expectation(InfraValue):
    name: str
    asserts: str
    probe: Probe
    severity: Literal["critical", "warn"]
    source: Literal["declared", "derived"]


class KnownGap(InfraValue):
    finding: str
    why: str
    owner: str
    ref: str


__all__ = ["Expectation", "KnownGap", "Probe"]
