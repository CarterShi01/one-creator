"""Build one minimal private Instance config without sending model secrets Home."""

from __future__ import annotations

import base64
import getpass
import hashlib
import ipaddress
import json
import os
import re
import stat
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from deployment.personal_first_run import (
    validate_handoff_public_key,
    validate_model_endpoint,
)

MODEL_PROVIDER_SCHEMA = "contextoctopus.model-provider/1"
HANDOFF_KEYS_SCHEMA = "contextoctopus.identity-handoff-keys/1"
ONBOARDING_SCHEMA = "contextoctopus.personal-onboarding/1"
_MAX_PRIVATE_BYTES = 64 * 1024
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


def _safe_text(value: Any, label: str, *, maximum: int) -> str:
    if not isinstance(value, str) or not value or len(value) > maximum:
        raise OnboardingError(f"{label} is required")
    if (
        "$" in value
        or "REPLACE_" in value
        or any(ord(character) < 32 or ord(character) == 127 for character in value)
    ):
        raise OnboardingError(f"{label} is invalid")
    return value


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


def _private_origin(target: str, value: str | None) -> tuple[str, str, str]:
    if target == "local":
        origin = value or "http://127.0.0.1:8787"
        if origin not in {"http://127.0.0.1:8787", "http://localhost:8787"}:
            raise OnboardingError("local Cockpit origin must be loopback port 8787")
        return origin, "127.0.0.1:8787,localhost:8787", "0"
    if target not in {"existing-server", "recommended-cloud"} or value is None:
        raise OnboardingError("remote Cockpit HTTPS origin is required")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as error:
        raise OnboardingError("remote Cockpit origin is invalid") from error
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
        or port == 0
    ):
        raise OnboardingError("remote Cockpit must be credential-free HTTPS")
    return f"https://{parsed.netloc}", parsed.netloc, "1"


def load_model_provider(path: Path) -> dict[str, str]:
    """Read one owner-only model input file; never accept keys on argv."""
    if not path.is_absolute():
        raise OnboardingError("model provider file must be absolute")
    try:
        info = path.lstat()
        if not (
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.geteuid()
            and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_size <= _MAX_PRIVATE_BYTES
        ):
            raise OnboardingError("model provider file must be owner-only")
        document = json.loads(path.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise OnboardingError("model provider file is unreadable") from error
    required = {"schema", "provider", "endpoint", "api_key", "model", "dimension"}
    if not isinstance(document, dict) or set(document) != required:
        raise OnboardingError("model provider file has invalid fields")
    if document.get("schema") != MODEL_PROVIDER_SCHEMA or document.get("provider") != "openai-compatible":
        raise OnboardingError("model provider type is unsupported")
    return model_provider_from_values(
        endpoint=document.get("endpoint"),
        api_key=document.get("api_key"),
        model=document.get("model"),
        dimension=document.get("dimension"),
    )


def model_provider_from_values(
    *,
    endpoint: Any,
    api_key: Any,
    model: Any,
    dimension: Any,
) -> dict[str, str]:
    """Validate model values collected by a local file, terminal, or loopback UI."""
    try:
        validated_endpoint = validate_model_endpoint(endpoint)
    except RuntimeError as error:
        raise OnboardingError("model provider endpoint is invalid") from error
    validated_api_key = _safe_text(api_key, "model API key", maximum=4096)
    validated_model = _safe_text(model, "embedding model", maximum=256)
    if isinstance(dimension, str) and dimension.isascii() and dimension.isdecimal():
        dimension = int(dimension)
    if type(dimension) is not int or not 1 <= dimension <= 65536:
        raise OnboardingError("embedding dimension is invalid")
    return {
        "endpoint": validated_endpoint,
        "api_key": validated_api_key,
        "model": validated_model,
        "dimension": str(dimension),
    }


def prompt_model_provider(
    *,
    input_fn=input,
    secret_fn=getpass.getpass,
) -> dict[str, str]:
    """Collect four local values; the secret prompt never echoes or enters argv."""
    endpoint = input_fn("Embedding API endpoint: ").strip()
    model = input_fn("Embedding model: ").strip()
    dimension = input_fn("Embedding dimension: ").strip()
    api_key = secret_fn("Embedding API key (input hidden): ").strip()
    return model_provider_from_values(
        endpoint=endpoint,
        api_key=api_key,
        model=model,
        dimension=dimension,
    )


def prompt_private_public_origin(
    target: str,
    *,
    input_fn=input,
) -> str | None:
    """Collect the remote Cockpit origin locally; loopback needs no question."""
    if target == "local":
        return None
    if target not in {"existing-server", "recommended-cloud"}:
        raise OnboardingError("deployment target is unsupported")
    value = input_fn("Private Cockpit HTTPS origin (for example https://brain.example.com): ").strip()
    if not value:
        raise OnboardingError("remote Cockpit HTTPS origin is required")
    return value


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


def build_personal_user_environment(
    *,
    target: str,
    official_home: str,
    private_public_origin: str | None,
    model_provider: dict[str, str],
    handoff_public_key_base64: str,
) -> dict[str, str]:
    """Derive every non-model field locally from placement and public Home data."""
    origin = _official_origin(official_home)
    private_origin, allowed_hosts, cookie_secure = _private_origin(
        target,
        private_public_origin,
    )
    expected_model = {"endpoint", "api_key", "model", "dimension"}
    if (
        set(model_provider) != expected_model
        or any(not isinstance(model_provider[name], str) for name in expected_model)
        or not model_provider["dimension"].isascii()
        or not model_provider["dimension"].isdecimal()
    ):
        raise OnboardingError("model provider input is incomplete")
    environment = {
        "OC_APP_ALLOWED_HOSTS": allowed_hosts,
        "OC_COOKIE_SECURE": cookie_secure,
        "OC_EMBEDDING_API_BASE": model_provider["endpoint"],
        "OC_EMBEDDING_API_KEY": model_provider["api_key"],
        "OC_EMBEDDING_DIMENSION": model_provider["dimension"],
        "OC_EMBEDDING_MODEL": model_provider["model"],
        "OC_HOME_HANDOFF_VERIFY_PUBLIC_KEY_B64": handoff_public_key_base64,
        "OC_OFFICIAL_HOME_ORIGIN": origin,
        "OC_PRIVATE_PUBLIC_ORIGIN": private_origin,
    }
    try:
        validate_model_endpoint(environment["OC_EMBEDDING_API_BASE"])
        validate_handoff_public_key(environment)
    except RuntimeError as error:
        raise OnboardingError("local onboarding input is invalid") from error
    return environment


def onboarding_summary(
    *,
    target: str,
    environment: dict[str, str],
) -> dict[str, Any]:
    """Return review evidence without the model key or verification material."""
    return {
        "schema": ONBOARDING_SCHEMA,
        "ready": True,
        "target": target,
        "official_home": environment["OC_OFFICIAL_HOME_ORIGIN"],
        "private_origin": environment["OC_PRIVATE_PUBLIC_ORIGIN"],
        "model_endpoint": environment["OC_EMBEDDING_API_BASE"],
        "model": environment["OC_EMBEDDING_MODEL"],
        "dimension": int(environment["OC_EMBEDDING_DIMENSION"]),
        "model_key_disclosed": False,
        "official_home_received_model_key": False,
    }
