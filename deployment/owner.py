"""Provision the first WorkOS-backed Owner after a private instance is ready."""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from deployment.compose import command_prefix
from deployment.docker_environment import local_docker_environment
from deployment.handoff import validated_endpoint
from deployment.instance import inspect_instance, maintenance_lock
from deployment.release import load_installed_release
from deployment.status import STATUS_SCHEMA

OWNER_IDENTITY_PLAN_SCHEMA = "contextoctopus.owner-identity-plan/1"
OWNER_IDENTITY_RESULT_SCHEMA = "contextoctopus.owner-identity-result/1"
ACCOUNT_DATABASE = "/var/lib/one-creator/storage/state/oc.db"
ACCOUNT_SERVICE = "oc-app"
IDENTITY_CLAIM_TTL_DAYS = 7
_USER_ID = re.compile(r"[a-z0-9][a-z0-9-]{1,31}")

Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]


class OwnerBootstrapError(RuntimeError):
    """The first WorkOS-backed Owner cannot be provisioned safely."""


def _run(command: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command), cwd=cwd, check=False, capture_output=True, text=True,
        timeout=30, env=local_docker_environment(),
    )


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


def execute_owner_identity(
    instance_root: Path,
    endpoint: str,
    status: dict[str, Any],
    *,
    user_id: str,
    email: str,
    display_name: str = "",
    docker: Path,
    runner: Runner = _run,
    apply: bool = False,
) -> dict[str, Any]:
    """Pre-authorize one verified email through the fixed Account CLI."""
    if apply is not True:
        raise OwnerBootstrapError("owner identity provisioning requires apply")
    if not docker.is_absolute() or not docker.is_file() or not os.access(docker, os.X_OK):
        raise OwnerBootstrapError("docker path must be an absolute executable file")
    plan = owner_identity_plan(
        instance_root, endpoint, status,
        user_id=user_id, email=email, display_name=display_name,
    )
    with maintenance_lock(instance_root):
        instance = inspect_instance(instance_root)
        release_id = instance.get("current_release_id")
        if (
            not isinstance(release_id, str)
            or instance.get("instance_id") != plan["instance_id"]
            or release_id != plan["release_id"]
        ):
            raise OwnerBootstrapError("instance changed after owner-identity planning")
        release = load_installed_release(instance_root / "releases" / release_id)
        prefix = command_prefix(docker, instance_root, release)
        command = (
            *prefix,
            "exec", "--no-TTY", ACCOUNT_SERVICE,
            "python", "-m", "oc_app.modules.account.adapters.users",
            "--database", ACCOUNT_DATABASE,
            "bootstrap-identity", plan["owner_id"],
            "--email", plan["owner_email"],
            "--name", plan["owner_display_name"],
            "--ttl-days", str(IDENTITY_CLAIM_TTL_DAYS),
        )
        try:
            result = runner(command, release.root)
        except (OSError, subprocess.SubprocessError) as error:
            raise OwnerBootstrapError("owner identity command failed") from error
    if result.returncode != 0:
        raise OwnerBootstrapError("owner bootstrap is closed or unavailable")
    if len(result.stdout.encode("utf-8")) > 8192 or not result.stdout.lstrip().startswith("✓"):
        raise OwnerBootstrapError("owner identity output is invalid")
    return {
        "schema": OWNER_IDENTITY_RESULT_SCHEMA,
        "ok": True,
        "instance_id": plan["instance_id"],
        "release_id": plan["release_id"],
        "owner_id": plan["owner_id"],
        "owner_email": plan["owner_email"],
        "login_url": plan["login_url"],
        "claim_ttl_days": plan["claim_ttl_days"],
        "authentication_authority": "workos",
        "local_password_created": False,
        "next_step": "open-login-url-now",
    }
