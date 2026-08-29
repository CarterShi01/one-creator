"""Typed desired-state topology declarations.

These values describe what infrastructure should exist.  They do not execute
deployments or probes and deliberately know nothing about YAML or Contexture.
"""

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


__all__ = ["InfraValue", "Machine"]
