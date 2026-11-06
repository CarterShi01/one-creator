"""Legacy Account capability document retained for migration compatibility.

Authorization owns effective capability assignments. Account keeps this
normalizer only to read pre-cutover rows and provide deterministic import
material; business code must not use it as the authorization authority.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


CATALOG_VERSION = 3
FULL_COLLABORATOR = "full-collaborator"
ACCOUNT_MANAGE = "account.manage"
RETIRED_PERMISSION_IDS = frozenset({"assistant.use"})


class PermissionPolicyError(ValueError):
    """An Account permission document violates the versioned catalog."""


@dataclass(frozen=True, slots=True)
class PermissionDefinition:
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


PERMISSIONS = (
    PermissionDefinition(
        "schedule.manage", "定时任务", "查看、创建、修改、暂停和立即运行定时任务。",
    ),
    PermissionDefinition(
        "automation.manage", "自动执行", "管理自动执行 Runner、策略和人工接管。",
        risk="elevated",
    ),
    PermissionDefinition(
        "runtime.workbench", "执行台", "进入并控制团队执行现场。",
        risk="elevated",
    ),
    PermissionDefinition(
        "runtime.infrastructure", "执行基础设施", "管理 Host、执行工作区和 Runner 放置。",
        risk="elevated",
    ),
    PermissionDefinition(
        "team.govern", "团队治理", "创建和裁决团队治理草案。",
    ),
    PermissionDefinition(
        "team.optimize", "团队优化", "运行 Team Ops、Skill 演化和例程。",
        risk="elevated",
    ),
    PermissionDefinition(
        "information.manage", "信息交互", "处理外部信息并批准经 Information Outbox 送达的回复。",
        risk="elevated",
    ),
    PermissionDefinition(
        "architecture.use", "架构能力", "使用 OC 架构能力和专用凭据。",
        risk="elevated",
    ),
)

PERMISSION_IDS = frozenset(item.id for item in PERMISSIONS)
PROFILE_DEFAULTS = {
    FULL_COLLABORATOR: PERMISSION_IDS,
}


def catalog_projection() -> dict:
    return {
        "version": CATALOG_VERSION,
        "profiles": [{
            "id": FULL_COLLABORATOR,
            "label": "完整协作者",
            "description": "除账号与权限管理外，可使用全部团队能力。",
        }],
        "permissions": [item.as_dict() for item in PERMISSIONS],
        "fixed_permissions": [{
            "id": ACCOUNT_MANAGE,
            "label": "账号与权限管理",
            "description": "邀请、停用成员并修改他人的能力权限。",
            "source": "owner-role",
            "delegable": False,
        }],
    }


def normalize_profile(value: object) -> str:
    profile = str(value or FULL_COLLABORATOR).strip()
    if profile not in PROFILE_DEFAULTS:
        raise PermissionPolicyError(f"unknown_permission_profile:{profile}")
    return profile


def normalize_overrides(value: object) -> dict[str, bool]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise PermissionPolicyError("permission_overrides_must_be_an_object")
    normalized: dict[str, bool] = {}
    for raw_id, enabled in value.items():
        permission_id = str(raw_id or "").strip()
        if permission_id == ACCOUNT_MANAGE:
            raise PermissionPolicyError("account_manage_is_not_delegable")
        if permission_id in RETIRED_PERMISSION_IDS:
            continue
        if permission_id not in PERMISSION_IDS:
            raise PermissionPolicyError(f"unknown_permission:{permission_id}")
        if type(enabled) is not bool:
            raise PermissionPolicyError(f"permission_override_must_be_boolean:{permission_id}")
        normalized[permission_id] = enabled
    return dict(sorted(normalized.items()))


def permission_revision(value: object) -> int:
    if value is None:
        return 1
    if type(value) is not int or value < 1:
        raise PermissionPolicyError("permission_revision_must_be_positive")
    return value


def effective_permissions(account: Mapping[str, object]) -> frozenset[str]:
    profile = normalize_profile(account.get("permission_profile"))
    permissions = set(PROFILE_DEFAULTS[profile])
    for permission_id, enabled in normalize_overrides(
        account.get("permission_overrides")
    ).items():
        if enabled:
            permissions.add(permission_id)
        else:
            permissions.discard(permission_id)
    if account.get("role") == "owner":
        permissions.add(ACCOUNT_MANAGE)
    else:
        permissions.discard(ACCOUNT_MANAGE)
    return frozenset(permissions)


def permission_projection(account: Mapping[str, object]) -> dict:
    profile = normalize_profile(account.get("permission_profile"))
    overrides = normalize_overrides(account.get("permission_overrides"))
    return {
        "permission_profile": profile,
        "permission_overrides": overrides,
        "permission_revision": permission_revision(account.get("permission_revision")),
        "effective_permissions": sorted(effective_permissions(account)),
    }


__all__ = [
    "ACCOUNT_MANAGE",
    "CATALOG_VERSION",
    "FULL_COLLABORATOR",
    "PERMISSIONS",
    "PERMISSION_IDS",
    "RETIRED_PERMISSION_IDS",
    "PermissionDefinition",
    "PermissionPolicyError",
    "catalog_projection",
    "effective_permissions",
    "normalize_overrides",
    "normalize_profile",
    "permission_projection",
    "permission_revision",
]
