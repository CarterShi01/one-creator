"""Discover the official Home's identity-handoff public key."""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import re
import urllib.error
import urllib.request
from typing import Any, Protocol
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


HANDOFF_KEYS_SCHEMA = "contextoctopus.identity-handoff-keys/1"
_MAX_HOME_BYTES = 32 * 1024
_KEY_ID = re.compile(r"[a-f0-9]{16,64}")


class OnboardingError(RuntimeError):
    """Local first-boot input or public Home discovery is invalid."""


class Response(Protocol):
    status: int

    def read(self, size: int = -1) -> bytes: ...

    def close(self) -> None: ...

    def geturl(self) -> str: ...


class Opener(Protocol):
    def __call__(self, request: urllib.request.Request, *, timeout: int) -> Response: ...


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _official_origin(value: str) -> str:
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as error:
        raise OnboardingError("official Home origin is invalid") from error
    hostname = (parsed.hostname or "").lower()
    try:
        ascii_hostname = hostname.encode("idna").decode("ascii")
    except UnicodeError as error:
        raise OnboardingError("official Home origin is invalid") from error
    private = hostname in {"localhost", "::1"} or hostname.endswith((".localhost", ".local"))
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        private = True
    if (
        parsed.scheme != "https"
        or not hostname
        or private
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
        or port == 0
    ):
        raise OnboardingError("official Home must be credential-free public HTTPS")
    authority = ascii_hostname if port is None else f"{ascii_hostname}:{port}"
    return f"https://{authority}"


def _default_open(request: urllib.request.Request, *, timeout: int) -> Response:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    return opener.open(request, timeout=timeout)


def discover_handoff_public_key(
    official_home: str,
    *,
    opener: Opener = _default_open,
) -> str:
    """Fetch only the active public handoff key over the pinned Home origin."""
    origin = _official_origin(official_home)
    url = origin + "/api/home/identity-handoff/keys"
    request = urllib.request.Request(
        url,
        headers={"accept": "application/json", "user-agent": "ContextOctopus-Installer/1"},
        method="GET",
    )
    try:
        response = opener(request, timeout=15)
    except (OSError, TimeoutError, urllib.error.URLError) as error:
        raise OnboardingError("official Home key discovery is unreachable") from error
    try:
        if response.status != 200 or response.geturl() != url:
            raise OnboardingError("official Home key discovery was rejected")
        raw = response.read(_MAX_HOME_BYTES + 1)
    finally:
        response.close()
    if len(raw) > _MAX_HOME_BYTES:
        raise OnboardingError("official Home key response is too large")
    try:
        document = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise OnboardingError("official Home key response is invalid") from error
    if (
        not isinstance(document, dict)
        or set(document) != {"schema", "issuer", "keys"}
        or document.get("schema") != HANDOFF_KEYS_SCHEMA
        or document.get("issuer") != origin
        or not isinstance(document.get("keys"), list)
        or len(document["keys"]) != 1
    ):
        raise OnboardingError("official Home key response is invalid")
    row = document["keys"][0]
    if (
        not isinstance(row, dict)
        or set(row) != {"key_id", "public_key_pem"}
        or not isinstance(row.get("key_id"), str)
        or not _KEY_ID.fullmatch(row["key_id"])
        or not isinstance(row.get("public_key_pem"), str)
    ):
        raise OnboardingError("official Home handoff key is invalid")
    try:
        public_key = serialization.load_pem_public_key(row["public_key_pem"].encode("ascii"))
    except (UnicodeEncodeError, ValueError, TypeError) as error:
        raise OnboardingError("official Home handoff key is invalid") from error
    if not isinstance(public_key, Ed25519PublicKey):
        raise OnboardingError("official Home handoff key is invalid")
    der = public_key.public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    if row["key_id"] != hashlib.sha256(der).hexdigest()[:24]:
        raise OnboardingError("official Home handoff key identity is invalid")
    return base64.b64encode(row["public_key_pem"].encode("ascii")).decode("ascii")
