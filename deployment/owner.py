"""Expose the existing Account first-owner protocol after a ready install."""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from deployment.compose import command_prefix
from deployment.handoff import validated_endpoint
from deployment.instance import inspect_instance, maintenance_lock
from deployment.release import load_release
from deployment.status import STATUS_SCHEMA

OWNER_LINK_PLAN_SCHEMA = "contextoctopus.owner-link-plan/1"
OWNER_LINK_RESULT_SCHEMA = "contextoctopus.owner-link-result/1"
ACCOUNT_DATABASE = "/var/lib/one-creator/storage/state/oc.db"
ACCOUNT_SERVICE = "oc-app"
BOOTSTRAP_TTL_MINUTES = 15
_BOOTSTRAP_CODE = re.compile(r"oc_bootstrap_[A-Za-z0-9_-]{20,128}")

Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]


class OwnerBootstrapError(RuntimeError):
    """The first-owner link cannot be issued safely."""


def _run(command: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    environment = {
        name: os.environ[name]
        for name in ("PATH", "HOME", "XDG_CONFIG_HOME", "DOCKER_HOST", "DOCKER_CONTEXT")
        if name in os.environ
    }
    return subprocess.run(
        list(command), cwd=cwd, check=False, capture_output=True, text=True,
        timeout=30, env=environment,
    )


def owner_link_plan(
    instance_root: Path,
    endpoint: str,
    status: dict[str, Any],
) -> dict[str, Any]:
    """Plan one existing Account bootstrap session without issuing its secret."""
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
    origin = validated_endpoint(endpoint, instance["target"])
    return {
        "schema": OWNER_LINK_PLAN_SCHEMA,
        "allowed": True,
        "instance_id": instance["instance_id"],
        "release_id": instance["current_release_id"],
        "target": instance["target"],
        "cockpit_url": origin + "/app",
        "ttl_seconds": BOOTSTRAP_TTL_MINUTES * 60,
        "one_time_secret": True,
        "secret_persisted_by_deployment": False,
        "account_authority": "private-instance",
        "flow": [
            "issue-short-lived-owner-link",
            "open-link-in-trusted-browser",
            "create-first-owner",
            "bootstrap-closes-permanently",
        ],
    }


def execute_owner_link(
    instance_root: Path,
    endpoint: str,
    status: dict[str, Any],
    *,
    docker: Path,
    runner: Runner = _run,
    apply: bool = False,
) -> dict[str, Any]:
    """Issue a link through fixed Account code; never store it in Deployment."""
    if apply is not True:
        raise OwnerBootstrapError("owner link issuance requires apply")
    if not docker.is_absolute() or not docker.is_file() or not os.access(docker, os.X_OK):
        raise OwnerBootstrapError("docker path must be an absolute executable file")
    plan = owner_link_plan(instance_root, endpoint, status)
    with maintenance_lock(instance_root):
        instance = inspect_instance(instance_root)
        release_id = instance.get("current_release_id")
        if (
            not isinstance(release_id, str)
            or instance.get("instance_id") != plan["instance_id"]
            or release_id != plan["release_id"]
        ):
            raise OwnerBootstrapError("instance changed after owner-link planning")
        release = load_release(instance_root / "releases" / release_id)
        prefix = command_prefix(docker, instance_root, release)
        command = (
            *prefix,
            "exec", "--no-TTY", ACCOUNT_SERVICE,
            "python", "-m", "oc_app.modules.account.adapters.users",
            "--database", ACCOUNT_DATABASE,
            "bootstrap-link",
            "--ttl-minutes", str(BOOTSTRAP_TTL_MINUTES),
            "--cockpit-url", plan["cockpit_url"],
        )
        try:
            result = runner(command, release.root)
        except (OSError, subprocess.SubprocessError) as error:
            raise OwnerBootstrapError("owner bootstrap command failed") from error
    if result.returncode != 0:
        raise OwnerBootstrapError("owner bootstrap is closed or unavailable")
    if len(result.stdout.encode("utf-8")) > 8192:
        raise OwnerBootstrapError("owner bootstrap output is invalid")
    expected_prefix = plan["cockpit_url"] + "#bootstrap="
    links = [
        word.strip()
        for line in result.stdout.splitlines()
        for word in line.split()
        if word.strip().startswith(expected_prefix)
    ]
    if len(links) != 1:
        raise OwnerBootstrapError("owner bootstrap output is invalid")
    link = links[0]
    code = link.removeprefix(expected_prefix)
    if not _BOOTSTRAP_CODE.fullmatch(code):
        raise OwnerBootstrapError("owner bootstrap output is invalid")
    return {
        "schema": OWNER_LINK_RESULT_SCHEMA,
        "ok": True,
        "instance_id": plan["instance_id"],
        "release_id": plan["release_id"],
        "url": link,
        "ttl_seconds": plan["ttl_seconds"],
        "contains_one_time_secret": True,
        "persisted_by_deployment": False,
        "next_step": "open-in-trusted-browser-now",
    }
