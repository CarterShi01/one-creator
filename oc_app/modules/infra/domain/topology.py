"""Typed desired-state topology declarations.

These values describe what infrastructure should exist.  They do not execute
deployments or probes and deliberately know nothing about YAML or Contexture.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class InfraValue(BaseModel):
    model_config = ConfigDict(extra="allow", frozen=True)


class Machine(InfraValue):
    name: str
    title: str = ""
    platform: str
    layer: str
    critical: bool = False

    @property
    def ref(self) -> str:
        return f"machine://{self.name}"


class HandSeat(InfraValue):
    """One runtime kind placed on one Machine; deliberately not Team Hand."""

    name: str
    title: str = ""
    engine: str
    machine_ref: str
    status: str = "active"
    critical: bool = False

    @property
    def ref(self) -> str:
        return f"hand://{self.name}"


class Component(InfraValue):
    name: str
    layer: str
    area: str
    category: Literal["mechanism", "hardware", "account"]
    critical: bool = False
    depends_on_refs: tuple[str, ...] = ()
    surfaces: tuple[str, ...] = ()

    @property
    def ref(self) -> str:
        return f"infra://{self.name}"


__all__ = ["Component", "HandSeat", "InfraValue", "Machine"]
