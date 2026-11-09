"""The address contract of an Instance for each placement."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit, urlunsplit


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
        raise HandoffError("a private-cloud connection must use HTTPS")
    netloc = hostname
    if ":" in hostname and not hostname.startswith("["):
        netloc = f"[{hostname}]"
    if port is not None:
        netloc += f":{port}"
    return urlunsplit((parsed.scheme, netloc, "", "", ""))
