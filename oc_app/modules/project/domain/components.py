"""Project component declaration, separate from per-call context selection."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


COMPONENTS = ("workitem", "intent")


class Component(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


class ComponentsConfig(BaseModel):
    """Closed, versioned declaration of capabilities carried by one Project."""

    model_config = ConfigDict(extra="forbid")

    version: Literal[2] = 2
    workitem: Component
    intent: Component

    @model_validator(mode="before")
    @classmethod
    def explicit_declaration_is_complete(cls, value: object) -> object:
        # An omitted Project.components gets its default through the Project
        # entity.  Once a components object is supplied, however, it declares a
        # closed capability set: accepting a partial mapping would make omitted
        # mean both “default on” and “not declared”.
        if isinstance(value, dict) and value:
            value = {name: item for name, item in value.items()
                     if name not in {"memory", "document"}}
            if value.get("version") == 1:
                value["version"] = 2
            missing = set(("version", *COMPONENTS)) - set(value)
            if missing:
                raise ValueError(f"components declaration is missing keys: {sorted(missing)}")
        return value

    def has(self, name: str) -> bool:
        if name not in COMPONENTS:
            raise ValueError(f"unknown Project component: {name}")
        return getattr(self, name).enabled


def default_components() -> ComponentsConfig:
    """Absence of a declaration means the Project has not narrowed itself."""

    return ComponentsConfig.model_validate({
        "version": 2,
        **{name: {"enabled": True} for name in COMPONENTS},
    })


__all__ = ["COMPONENTS", "Component", "ComponentsConfig", "default_components"]
