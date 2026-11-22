"""Versioned capability catalog owned by Authorization.

Capabilities answer whether a principal may operate a product surface. They do
not grant visibility to a tenant or resource; scope membership is evaluated
independently by the policy engine.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .errors import AuthorizationError


CATALOG_VERSION = 5
FULL_COLLABORATOR = "full-collaborator"
ACCOUNT_MANAGE = "account.manage"
#: Ids that no code checks any more. Stored assignment rows keep them; reads
#: and writes skip them, so they never reach a member's switches (06-F18).
RETIRED_CAPABILITY_IDS = frozenset({
    "assistant.use", "schedule.manage", "automation.manage",
    "runtime.workbench", "runtime.infrastructure",
    # Merged into team.govern (R1-6): one Team permission drafts and decides.
    "team.optimize",
})


@dataclass(frozen=True, slots=True)
class CapabilityDefinition:
    id: str
    label: str
    description: str
    risk: str = "standard"
    default_profiles: tuple[str, ...] = (FULL_COLLABORATOR,)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "description": self.description,
            "risk": self.risk,
            "default_profiles": list(self.default_profiles),
        }


CAPABILITIES = (
    CapabilityDefinition("team.govern", "团队治理", "提出并裁决团队变更草案（人建或知识同步）。"),
    CapabilityDefinition("information.manage", "信息交互", "处理外部信息并批准经 Information Outbox 送达的回复。", "elevated"),
    CapabilityDefinition("architecture.use", "架构能力", "使用 OC 架构能力和专用凭据。", "elevated"),
)
CAPABILITY_IDS = frozenset(item.id for item in CAPABILITIES)
PROFILE_DEFAULTS = {FULL_COLLABORATOR: CAPABILITY_IDS}


def normalize_profile(value: object) -> str:
    profile = str(value or FULL_COLLABORATOR).strip()
    if profile not in PROFILE_DEFAULTS:
        raise AuthorizationError(f"unknown_capability_profile:{profile}")
    return profile


def normalize_overrides(value: object) -> tuple[tuple[str, bool], ...]:
    if value is None:
        return ()
    if not isinstance(value, Mapping):
        raise AuthorizationError("capability_overrides_must_be_an_object")
    normalized: dict[str, bool] = {}
    for raw_id, enabled in value.items():
        capability_id = str(raw_id or "").strip()
        if capability_id == ACCOUNT_MANAGE:
            raise AuthorizationError("account_manage_is_role_derived")
        if capability_id in RETIRED_CAPABILITY_IDS:
            continue
        if capability_id not in CAPABILITY_IDS:
            raise AuthorizationError(f"unknown_capability:{capability_id}")
        if type(enabled) is not bool:
            raise AuthorizationError(f"capability_override_must_be_boolean:{capability_id}")
        normalized[capability_id] = enabled
    return tuple(sorted(normalized.items()))


def effective_capabilities(
    profile_id: str,
    overrides: tuple[tuple[str, bool], ...],
    *,
    tenant_role: str | None = None,
) -> frozenset[str]:
    capabilities = set(PROFILE_DEFAULTS[normalize_profile(profile_id)])
    for capability_id, enabled in normalize_overrides(dict(overrides)):
        if enabled:
            capabilities.add(capability_id)
        else:
            capabilities.discard(capability_id)
    if tenant_role in {"owner", "admin"}:
        capabilities.add(ACCOUNT_MANAGE)
    else:
        capabilities.discard(ACCOUNT_MANAGE)
    return frozenset(capabilities)


def catalog_projection() -> dict:
    return {
        "version": CATALOG_VERSION,
        "profiles": [{
            "id": FULL_COLLABORATOR,
            "label": "完整协作者",
            "description": "除账号与权限管理外，可使用全部团队能力。",
        }],
        "capabilities": [item.as_dict() for item in CAPABILITIES],
        "role_derived_capabilities": [{
            "id": ACCOUNT_MANAGE,
            "roles": ["owner", "admin"],
            "delegable": False,
        }],
    }


__all__ = [
    "ACCOUNT_MANAGE",
    "CAPABILITIES",
    "CAPABILITY_IDS",
    "CATALOG_VERSION",
    "FULL_COLLABORATOR",
    "PROFILE_DEFAULTS",
    "RETIRED_CAPABILITY_IDS",
    "CapabilityDefinition",
    "catalog_projection",
    "effective_capabilities",
    "normalize_overrides",
    "normalize_profile",
]
