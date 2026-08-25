"""Pure Account invariants independent of persistence and cryptography."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping


USER_ID_PATTERN = re.compile(r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$")
RESERVED_USER_IDS = frozenset(
    {
        "_platform", "platform", "admin", "system", "root", "oc", "hermes",
        "founder", "anonymous", "public", "users", "all", "none", "null",
    }
)
ACCOUNT_ROLES = frozenset({"owner", "member"})
ACCOUNT_STATUSES = frozenset({"invited", "active", "suspended"})
MIN_PASSWORD_CHARS = 8
MAX_USERS = 200


class AccountPolicyError(ValueError):
    """A supplied value violates an Account invariant."""


def validate_user_id(value: object) -> str:
    user_id = str(value or "").strip()
    if not USER_ID_PATTERN.fullmatch(user_id):
        raise AccountPolicyError(
            "user id 必须匹配 ^[a-z][a-z0-9-]{1,31}$(小写字母开头,只含小写字母/数字/连字符)"
        )
    if user_id in RESERVED_USER_IDS:
        raise AccountPolicyError(f"user id 是保留字:{user_id}")
    return user_id


def validate_password(value: object) -> str:
    password = str(value or "")
    if len(password) < MIN_PASSWORD_CHARS:
        raise AccountPolicyError(f"密码至少 {MIN_PASSWORD_CHARS} 位")
    return password


def validate_role(value: object) -> str:
    role = str(value or "")
    if role not in ACCOUNT_ROLES:
        raise AccountPolicyError("role 只能是 owner / member")
    return role


def validate_status(value: object) -> str:
    status = str(value or "")
    if status not in ACCOUNT_STATUSES:
        raise AccountPolicyError("status 只能是 invited / active / suspended")
    return status


def status_change_error(
    users: Iterable[Mapping[str, object]],
    subject: Mapping[str, object],
    target_status: str,
) -> str | None:
    """Return the stable business error for a prohibited status change."""
    if target_status != "suspended" or subject.get("role") != "owner":
        return None
    active_owner_count = sum(
        user.get("role") == "owner" and user.get("status") == "active"
        for user in users
    )
    return "last_owner" if active_owner_count <= 1 else None


__all__ = [
    "ACCOUNT_ROLES", "ACCOUNT_STATUSES", "AccountPolicyError", "MAX_USERS",
    "MIN_PASSWORD_CHARS", "RESERVED_USER_IDS", "USER_ID_PATTERN",
    "status_change_error", "validate_password", "validate_role",
    "validate_status", "validate_user_id",
]
