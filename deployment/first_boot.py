"""Complete the human-reviewed first boot of one private Personal Instance."""

from __future__ import annotations

import os
import subprocess
import time
import webbrowser
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from deployment.owner import execute_owner_identity
from deployment.pairing import claim_status, pairing_review, refresh_activation

FIRST_BOOT_PLAN_SCHEMA = "contextoctopus.first-boot-plan/1"
FIRST_BOOT_RESULT_SCHEMA = "contextoctopus.first-boot-result/2"

Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]
OpenBrowser = Callable[[str], bool]
Clock = Callable[[], float]
Sleeper = Callable[[float], None]
ReviewNotifier = Callable[[dict[str, Any]], None]


class FirstBootError(RuntimeError):
    """The reviewed Owner handoff could not be completed safely."""


def first_boot_plan(instance_root: Path) -> dict[str, Any]:
    """Describe the one remaining human step without returning claim secrets."""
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
    if not isinstance(login_url, str) or not login_url:
        raise FirstBootError("private Owner login URL is unavailable")
    login_opened = _open(open_browser, login_url)
    return {
        "schema": FIRST_BOOT_RESULT_SCHEMA,
        "ok": True,
        "state": "ready_for_login",
        "instance_id": claimed["instance_id"],
        "plan_id": activation["plan_id"],
        "activation_state": activation["state"],
        "owner_id": owner["id"],
        "owner_email": owner["email"],
        "login_url": login_url,
        "claim_review_opened": review_opened,
        "login_opened": login_opened,
        "authentication_authority": "workos",
        "local_password_created": False,
    }
