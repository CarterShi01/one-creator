"""Provider-neutral authority granted by Brain to one Hand allocation."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ExecutionGrant(BaseModel):
    """Immutable business/policy ceiling; it contains no Provider DTO or secret."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.execution-grant/1"] = "oc.execution-grant/1"
    project_ref: str = Field(pattern=r"^project://")
    workitem_ref: str = Field(pattern=r"^workitem://")
    card_ref: str = Field(pattern=r"^card://")
    role_ref: str = Field(pattern=r"^agent://")
    executor_kind: str = Field(min_length=1, max_length=128)
    machine_ref: str = Field(pattern=r"^machine://")
    machine_platform: str = Field(min_length=1, max_length=64)
    tool_policy: dict[str, Any]

    @model_validator(mode="after")
    def policy_is_closed(self) -> "ExecutionGrant":
        policy = self.tool_policy
        if set(policy) != {"version", "filesystem", "shell", "network", "derived_from"}:
            raise ValueError("ExecutionGrant ToolPolicy shape is invalid")
        derived = policy.get("derived_from")
        if (policy.get("version") != 1
                or policy.get("filesystem") not in {"read-only", "workspace-write"}
                or not isinstance(policy.get("shell"), bool)
                or not isinstance(policy.get("network"), bool)
                or not isinstance(derived, dict)
                or set(derived) != {"autonomy", "risk", "intent", "kind"}
                or any(not isinstance(value, str) or not value for value in derived.values())):
            raise ValueError("ExecutionGrant ToolPolicy values are invalid")
        return self


__all__ = ["ExecutionGrant"]
