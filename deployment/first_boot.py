"""Complete the human-reviewed first boot of one private Personal Instance."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import time
import webbrowser
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from deployment.handoff import validated_endpoint
from deployment.instance import inspect_instance, write_receipt
from deployment.owner import execute_owner_identity
from deployment.pairing import claim_status, pairing_review, refresh_activation

FIRST_BOOT_PLAN_SCHEMA = "contextoctopus.first-boot-plan/1"
FIRST_BOOT_RESULT_SCHEMA = "contextoctopus.first-boot-result/2"
FIRST_BOOT_COMPLETION_SCHEMA = "contextoctopus.first-boot-completion/1"
FIRST_BOOT_COMPLETION_FILE = "first-boot.json"

Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]
OpenBrowser = Callable[[str], bool]
Clock = Callable[[], float]
Sleeper = Callable[[float], None]
ReviewNotifier = Callable[[dict[str, Any]], None]


class FirstBootError(RuntimeError):
    """The reviewed Owner handoff could not be completed safely."""


def _load_completion(instance_root: Path) -> dict[str, Any] | None:
    path = instance_root / "state" / "receipts" / FIRST_BOOT_COMPLETION_FILE
    if not path.exists() and not path.is_symlink():
        return None
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags)
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not (
                stat.S_ISREG(info.st_mode)
                and info.st_uid == os.geteuid()
                and info.st_nlink == 1
                and stat.S_IMODE(info.st_mode) == 0o600
                and info.st_size <= 32 * 1024
            ):
                raise FirstBootError("first boot completion receipt is invalid")
            document = json.loads(stream.read(32 * 1024 + 1))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise FirstBootError("first boot completion receipt is unreadable") from error
    required = {
        "schema", "instance_id", "plan_id", "activation_state", "owner_id",
        "owner_email", "login_url", "authentication_authority",
        "local_password_created",
    }
    instance = inspect_instance(instance_root)
    if not (
        isinstance(document, dict)
        and set(document) == required
        and document.get("schema") == FIRST_BOOT_COMPLETION_SCHEMA
        and document.get("instance_id") == instance["instance_id"]
        and document.get("plan_id") in {"free", "personal_pro", "enterprise"}
        and document.get("activation_state") in {"active", "free"}
        and all(
            isinstance(document.get(name), str) and bool(document[name])
            for name in ("owner_id", "owner_email", "login_url")
        )
        and document.get("authentication_authority") == "workos"
        and document.get("local_password_created") is False
    ):
        raise FirstBootError("first boot completion receipt is invalid")
    return document


def _result_from_completion(
    document: dict[str, Any],
    *,
    login_opened: bool,
) -> dict[str, Any]:
    return {
        "schema": FIRST_BOOT_RESULT_SCHEMA,
        "ok": True,
        "state": "ready_for_login",
        "instance_id": document["instance_id"],
        "plan_id": document["plan_id"],
        "activation_state": document["activation_state"],
        "owner_id": document["owner_id"],
        "owner_email": document["owner_email"],
        "login_url": document["login_url"],
        "claim_review_opened": False,
        "login_opened": login_opened,
        "authentication_authority": "workos",
        "local_password_created": False,
    }


def first_boot_plan(instance_root: Path) -> dict[str, Any]:
    """Describe the one remaining human step without returning claim secrets."""
    completed = _load_completion(instance_root)
    if completed is not None:
        return {
            "schema": FIRST_BOOT_PLAN_SCHEMA,
            "allowed": True,
            "state": "ready_for_login",
            "instance_id": completed["instance_id"],
            "claim_url": None,
            "expires_at": None,
            "authentication_authority": "workos",
            "local_password_created": False,
            "steps": ["sign-in"],
        }
    review = pairing_review(instance_root)
    return {
        "schema": FIRST_BOOT_PLAN_SCHEMA,
        "allowed": True,
        "state": review["state"],
        "instance_id": review["instance_id"],
        "claim_url": review.get("claim_url"),
        "expires_at": review.get("expires_at"),
        "authentication_authority": "workos",
        "local_password_created": False,
        "steps": (
            ["review-instance-claim", "wait-for-acceptance", "activate-plan", "provision-private-owner", "sign-in"]
            if review["state"] == "waiting_for_owner"
            else ["activate-plan", "provision-private-owner", "sign-in"]
        ),
    }


def first_boot_complete(instance_root: Path) -> bool:
    """Validate the existing completion receipt before reporting Owner readiness."""
    return _load_completion(instance_root) is not None


def _open(open_browser: OpenBrowser, url: str) -> bool:
    try:
        return bool(open_browser(url))
    except (OSError, webbrowser.Error):
        return False


def complete_first_boot(
    instance_root: Path,
    endpoint: str,
    status: dict[str, Any],
    *,
    docker: Path,
    timeout_seconds: int = 900,
    open_browser: OpenBrowser = webbrowser.open,
    clock: Clock = time.monotonic,
    sleep: Sleeper = time.sleep,
    claim_reader: Callable[[Path], dict[str, Any]] = claim_status,
    activation_reader: Callable[[Path], dict[str, Any]] = refresh_activation,
    owner_executor: Callable[..., dict[str, Any]] = execute_owner_identity,
    owner_runner: Runner | None = None,
    review_notifier: ReviewNotifier | None = None,
    apply: bool = False,
) -> dict[str, Any]:
    """Wait for the Home claim, bind activation, and provision the private Owner."""
    if apply is not True:
        raise FirstBootError("first boot completion requires apply")
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 3600:
        raise FirstBootError("claim timeout must be between 1 and 3600 seconds")
    if not docker.is_absolute() or not docker.is_file() or not os.access(docker, os.X_OK):
        raise FirstBootError("docker path must be an absolute executable file")
    instance = inspect_instance(instance_root)
    endpoint = validated_endpoint(endpoint, instance["target"])
    login_prefix = endpoint.rstrip("/") + "/api/auth/start?"
    completed = _load_completion(instance_root)
    if completed is not None:
        if not completed["login_url"].startswith(login_prefix):
            raise FirstBootError("first boot completion login URL is invalid")
        return _result_from_completion(
            completed,
            login_opened=_open(open_browser, completed["login_url"]),
        )
    plan = first_boot_plan(instance_root)
    claim_url = plan.get("claim_url")
    if review_notifier is not None:
        review_notifier(plan)
    review_opened = isinstance(claim_url, str) and _open(open_browser, claim_url)
    deadline = clock() + timeout_seconds
    while True:
        claimed = claim_reader(instance_root)
        if claimed.get("state") == "claimed":
            break
        if claimed.get("state") != "waiting_for_owner":
            raise FirstBootError("official Home returned an invalid claim state")
        retry = claimed.get("retry_after_seconds")
        if type(retry) is not int or not 1 <= retry <= 30:
            raise FirstBootError("official Home returned an invalid claim retry interval")
        remaining = deadline - clock()
        if remaining <= 0:
            raise FirstBootError("Instance claim was not accepted before the timeout")
        sleep(min(float(retry), remaining))
    owner = claimed.get("owner")
    if not (
        isinstance(owner, dict)
        and set(owner) == {"id", "email", "display_name"}
        and all(isinstance(value, str) for value in owner.values())
        and isinstance(claimed.get("instance_id"), str)
        and bool(claimed["instance_id"])
    ):
        raise FirstBootError("claimed Owner identity is invalid")
    activation = activation_reader(instance_root)
    if not (
        isinstance(activation, dict)
        and activation.get("state") in {"active", "free"}
        and activation.get("plan_id") in {"free", "personal_pro", "enterprise"}
    ):
        raise FirstBootError("Instance activation result is invalid")
    owner_arguments: dict[str, Any] = {
        "user_id": owner["id"],
        "email": owner["email"],
        "display_name": owner["display_name"],
        "docker": docker,
        "apply": True,
    }
    if owner_runner is not None:
        owner_arguments["runner"] = owner_runner
    provisioned = owner_executor(instance_root, endpoint, status, **owner_arguments)
    login_url = provisioned.get("login_url") if isinstance(provisioned, dict) else None
    if (
        not isinstance(login_url, str)
        or not login_url.startswith(login_prefix)
    ):
        raise FirstBootError("private Owner login URL is unavailable")
    completion = {
        "schema": FIRST_BOOT_COMPLETION_SCHEMA,
        "instance_id": claimed["instance_id"],
        "plan_id": activation["plan_id"],
        "activation_state": activation["state"],
        "owner_id": owner["id"],
        "owner_email": owner["email"],
        "login_url": login_url,
        "authentication_authority": "workos",
        "local_password_created": False,
    }
    write_receipt(
        instance_root,
        FIRST_BOOT_COMPLETION_FILE,
        completion,
        apply=True,
    )
    result = _result_from_completion(
        completion,
        login_opened=_open(open_browser, login_url),
    )
    result["claim_review_opened"] = review_opened
    return result
