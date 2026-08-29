"""Project feature switches, separate from deployable units and UI components."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


PROJECT_FEATURES = ("workitem", "intent")


class ProjectFeature(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


class ProjectFeatures(BaseModel):
    """Closed, versioned declaration of capabilities carried by one Project."""

    model_config = ConfigDict(extra="forbid")

    version: Literal[2] = 2
    workitem: ProjectFeature
    intent: ProjectFeature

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
            missing = set(("version", *PROJECT_FEATURES)) - set(value)
            if missing:
                raise ValueError(f"components declaration is missing keys: {sorted(missing)}")
        return value

    def has(self, name: str) -> bool:
        if name not in PROJECT_FEATURES:
            raise ValueError(f"unknown Project feature: {name}")
        return getattr(self, name).enabled


def default_project_features() -> ProjectFeatures:
    """Absence of a declaration means the Project has not narrowed itself."""

    return ProjectFeatures.model_validate({
        "version": 2,
        **{name: {"enabled": True} for name in PROJECT_FEATURES},
    })


__all__ = [
    "PROJECT_FEATURES", "ProjectFeature", "ProjectFeatures",
    "default_project_features",
]
