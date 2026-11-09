"""Provision the first WorkOS-backed Owner after a private instance is ready."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from deployment.handoff import validated_endpoint
from deployment.instance import STATUS_SCHEMA, inspect_instance

OWNER_IDENTITY_PLAN_SCHEMA = "contextoctopus.owner-identity-plan/1"
OWNER_IDENTITY_RESULT_SCHEMA = "contextoctopus.owner-identity-result/1"
IDENTITY_CLAIM_TTL_DAYS = 7
_USER_ID = re.compile(r"[a-z0-9][a-z0-9-]{1,31}")

class OwnerBootstrapError(RuntimeError):
    """The first WorkOS-backed Owner cannot be provisioned safely."""


def _identity(user_id: str, email: str, display_name: str) -> tuple[str, str, str]:
    selected_id = str(user_id or "").strip()
    selected_email = str(email or "").strip().lower()
    selected_name = str(display_name or "").strip()
    if not _USER_ID.fullmatch(selected_id):
        raise OwnerBootstrapError("owner id is invalid")
    if (
        len(selected_email) > 254
        or selected_email.count("@") != 1
        or selected_email.startswith("@")
        or selected_email.endswith("@")
        or any(character.isspace() for character in selected_email)
    ):
        raise OwnerBootstrapError("owner email is invalid")
    if len(selected_name) > 80 or any(ord(character) < 32 for character in selected_name):
        raise OwnerBootstrapError("owner display name is invalid")
    return selected_id, selected_email, selected_name


def owner_identity_plan(
    instance_root: Path,
    endpoint: str,
    status: dict[str, Any],
    *,
    user_id: str,
    email: str,
    display_name: str = "",
) -> dict[str, Any]:
    """Plan first-owner membership without creating any authentication secret."""
    instance = inspect_instance(instance_root)
    if not (
        status.get("schema") == STATUS_SCHEMA
        and status.get("installed") is True
        and status.get("live") is True
        and status.get("ready") is True
        and status.get("instance_id") == instance["instance_id"]
        and status.get("release_id") == instance["current_release_id"]
    ):
        raise OwnerBootstrapError("instance must be ready before first-owner setup")
    selected_id, selected_email, selected_name = _identity(user_id, email, display_name)
    origin = validated_endpoint(endpoint, instance["target"])
    login_url = origin + "/v1/auth/start?" + urlencode({"return_to": "/cockpit"})
    return {
        "schema": OWNER_IDENTITY_PLAN_SCHEMA,
        "allowed": True,
        "instance_id": instance["instance_id"],
        "release_id": instance["current_release_id"],
        "target": instance["target"],
        "owner_id": selected_id,
        "owner_email": selected_email,
        "owner_display_name": selected_name,
        "login_url": login_url,
        "claim_ttl_days": IDENTITY_CLAIM_TTL_DAYS,
        "authentication_authority": "workos",
        "local_password_created": False,
        "account_authority": "private-instance",
        "flow": [
            "preauthorize-owner-email",
            "open-login-in-trusted-browser",
            "authenticate-with-workos",
            "bind-verified-identity",
        ],
    }
