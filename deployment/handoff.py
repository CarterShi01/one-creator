"""Non-secret handoff from a ready instance to the existing OC Client."""

from __future__ import annotations

import ipaddress
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from deployment.instance import inspect_instance
from deployment.status import STATUS_SCHEMA

HANDOFF_SCHEMA = "contextoctopus.agent-connection-handoff/1"


class HandoffError(ValueError):
    """A connection handoff would be ambiguous or expose an unsafe endpoint."""


def validated_endpoint(value: str, target: str) -> str:
    """Validate a user-facing instance origin for one deployment placement."""
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as error:
        raise HandoffError("connection endpoint is invalid") from error
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
        or any(ord(character) <= 32 or ord(character) == 127 for character in value)
        or "\\" in value
        or "?" in value
        or "#" in value
        or port == 0
    ):
        raise HandoffError("connection endpoint must be an origin without credentials")
    hostname = parsed.hostname.lower()
    loopback = hostname == "localhost"
    try:
        loopback = loopback or ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        pass
    if target == "local" and (parsed.scheme != "http" or not loopback):
        raise HandoffError("local connection must use loopback HTTP")
    if target != "local" and parsed.scheme != "https":
        raise HandoffError("remote connection must use HTTPS")
    netloc = hostname
    if ":" in hostname and not hostname.startswith("["):
        netloc = f"[{hostname}]"
    if port is not None:
        netloc += f":{port}"
    return urlunsplit((parsed.scheme, netloc, "", "", ""))


def connection_handoff(
    instance_root: Path,
    endpoint: str,
    status: dict[str, Any],
) -> dict[str, Any]:
    """Return argv and ownership boundaries, never a credential or shell text."""
    instance = inspect_instance(instance_root)
    if not (
        status.get("schema") == STATUS_SCHEMA
        and status.get("installed") is True
        and status.get("live") is True
        and status.get("ready") is True
        and status.get("instance_id") == instance["instance_id"]
        and status.get("release_id") == instance["current_release_id"]
    ):
        raise HandoffError("instance must be ready before connecting an Agent")
    origin = validated_endpoint(endpoint, instance["target"])
    return {
        "schema": HANDOFF_SCHEMA,
        "instance_id": instance["instance_id"],
        "release_id": instance["current_release_id"],
        "target": instance["target"],
        "endpoint": origin,
        "contains_credential": False,
        "credential_authority": "private-instance-device-authorization",
        "client_command_argv": ["oc", "connect", "--server", origin],
        "deployment_complete": True,
        "distribution_complete": False,
        "next_owner": "distribution",
    }


def viewer_connection(
    instance_root: Path,
    endpoint: str,
    status: dict[str, Any],
    *,
    owner_setup_complete: bool,
) -> dict[str, Any]:
    """Describe browser/desktop access without granting a workload credential."""
    handoff = connection_handoff(instance_root, endpoint, status)
    origin = handoff["endpoint"]
    return {
        "schema": "contextoctopus.viewer-connection/1",
        "ok": True,
        "instance_id": handoff["instance_id"],
        "release_id": handoff["release_id"],
        "endpoint": origin,
        "workspace_url": origin + "/cockpit",
        "login_url": origin + "/api/auth/start?return_to=%2Fcockpit",
        "owner_setup": "complete" if owner_setup_complete else "required",
        "authentication_authority": "private-instance-browser-session",
        "contains_credential": False,
        "desktop_requires": ["OC-application", "HTTPS-reachability", "private-member-sign-in"],
        "agent_authorized": False,
    }
