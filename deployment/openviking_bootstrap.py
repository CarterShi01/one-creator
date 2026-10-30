"""Provision one private OpenViking account without disclosing its user key."""

from __future__ import annotations

import ipaddress
import json
import os
import re
import secrets
import stat
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from deployment.instance import inspect_instance
from deployment.personal_first_run import PERSONAL_SECRET_FILE

OPENVIKING_CLIENT_SCHEMA = "contextoctopus.openviking-client/1"
OPENVIKING_CLIENT_FILE = "openviking-client.json"
_MAX_BYTES = 64 * 1024
_INSTANCE_ID = re.compile(r"[0-9a-f]{32}")


class OpenVikingBootstrapError(RuntimeError):
    """Provisioning failed without retaining response bodies or credentials."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _private_json(path: Path) -> dict[str, Any]:
    try:
        info = path.lstat()
        if not (
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.geteuid()
            and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_size <= _MAX_BYTES
        ):
            raise OpenVikingBootstrapError("private OpenViking input is unsafe")
        value = json.loads(path.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise OpenVikingBootstrapError("private OpenViking input is unreadable") from error
    if not isinstance(value, dict):
        raise OpenVikingBootstrapError("private OpenViking input is invalid")
    return value


def _write_private(path: Path, document: dict[str, Any]) -> None:
    try:
        parent_info = path.parent.lstat()
    except OSError as error:
        raise OpenVikingBootstrapError("OpenViking client state directory is unavailable") from error
    if not (
        stat.S_ISDIR(parent_info.st_mode)
        and parent_info.st_uid == os.geteuid()
        and stat.S_IMODE(parent_info.st_mode) == 0o700
    ):
        raise OpenVikingBootstrapError("OpenViking client state directory is unsafe")
    payload = (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
    temporary = path.parent / f".{path.name}.{secrets.token_hex(8)}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(temporary, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600, follow_symlinks=False)
        parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    except OSError as error:
        raise OpenVikingBootstrapError("OpenViking client state cannot be written") from error
    finally:
        if temporary.exists():
            temporary.unlink()


def _endpoint(value: str, *, expected: str = "http://172.30.0.3:1933") -> str:
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as error:
        raise OpenVikingBootstrapError("OpenViking endpoint is invalid") from error
    if (
        parsed.scheme != "http"
        or not parsed.hostname
        or port != 1933
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise OpenVikingBootstrapError("OpenViking endpoint is outside the private service boundary")
    try:
        address = ipaddress.ip_address(parsed.hostname)
    except ValueError as error:
        raise OpenVikingBootstrapError("OpenViking endpoint is outside the private service boundary") from error
    if not (address.is_private or address.is_loopback) or value.rstrip("/") != expected.rstrip("/"):
        raise OpenVikingBootstrapError("OpenViking endpoint is outside the private service boundary")
    return expected.rstrip("/")


def _post(endpoint: str, route: str, root_key: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(
        endpoint + route,
        data=json.dumps(body, separators=(",", ":")).encode(),
        headers={
            "accept": "application/json",
            "content-type": "application/json",
            "x-api-key": root_key,
        },
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    try:
        response = opener.open(request, timeout=15)
    except urllib.error.HTTPError as error:
        response = error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise OpenVikingBootstrapError("OpenViking admin endpoint is unreachable") from error
    try:
        raw = response.read(_MAX_BYTES + 1)
        response_status = response.status
    finally:
        response.close()
    if not isinstance(response_status, int):
        raise OpenVikingBootstrapError("OpenViking admin response has no status")
    status = response_status
    if len(raw) > _MAX_BYTES:
        raise OpenVikingBootstrapError("OpenViking admin response is too large")
    try:
        document = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise OpenVikingBootstrapError("OpenViking admin response is invalid") from error
    if not isinstance(document, dict):
        raise OpenVikingBootstrapError("OpenViking admin response is invalid")
    return status, document


def _user_key(status: int, document: dict[str, Any]) -> str:
    result = document.get("result")
    key = result.get("user_key") if isinstance(result, dict) else None
    if status != 200 or document.get("status") != "ok" or not isinstance(key, str) or len(key) < 32:
        raise OpenVikingBootstrapError("OpenViking did not return a valid private user key")
    return key


def provision_openviking(
    instance_root: Path,
    endpoint: str,
    *,
    instance_id: str | None = None,
    apply: bool = False,
) -> dict[str, Any]:
    """Create or rotate the one Instance user, atomically retaining the key."""
    if apply is not True:
        raise OpenVikingBootstrapError("OpenViking provisioning requires apply")
    if instance_id is None:
        instance_id = inspect_instance(instance_root)["instance_id"]
    if not isinstance(instance_id, str) or not _INSTANCE_ID.fullmatch(instance_id):
        raise OpenVikingBootstrapError("Instance identity is invalid")
    private = _private_json(instance_root / "config" / PERSONAL_SECRET_FILE)
    environment = private.get("environment")
    if not isinstance(environment, dict):
        raise OpenVikingBootstrapError("Personal secret environment is invalid")
    root_key = environment.get("OC_OPENVIKING_ROOT_API_KEY")
    account_seed = environment.get("OC_OPENVIKING_ACCOUNT_SEED")
    if (
        not isinstance(root_key, str)
        or len(root_key) < 48
        or not isinstance(account_seed, str)
        or len(account_seed) < 48
    ):
        raise OpenVikingBootstrapError("OpenViking bootstrap credentials are invalid")
    server = _private_json(instance_root / "config" / "openviking.json").get("server")
    if not isinstance(server, dict) or server.get("root_api_key") != root_key:
        raise OpenVikingBootstrapError("OpenViking root credential does not match server config")

    base = _endpoint(endpoint)
    account_id = "contextoctopus-" + instance_id
    user_id = "contextoctopus"
    status, document = _post(base, "/api/v1/admin/accounts", root_key, {
        "account_id": account_id,
        "admin_user_id": user_id,
        "seed": account_seed,
    })
    operation = "created"
    if status != 200:
        status, document = _post(
            base,
            f"/api/v1/admin/accounts/{account_id}/users/{user_id}/key",
            root_key,
            {"seed": account_seed},
        )
        operation = "rotated"
    key = _user_key(status, document)
    _write_private(instance_root / "config" / OPENVIKING_CLIENT_FILE, {
        "schema": OPENVIKING_CLIENT_SCHEMA,
        "account_id": account_id,
        "user_id": user_id,
        "api_key": key,
    })
    return {
        "schema": "contextoctopus.openviking-bootstrap/1",
        "ok": True,
        "operation": operation,
        "account_id": account_id,
        "user_id": user_id,
        "credential_disclosed": False,
    }


def provision_isolated_openviking(
    instance_root: Path,
    endpoint: str,
    *,
    instance_id: str,
    apply: bool = False,
) -> dict[str, Any]:
    """Provision the same Instance account on one exact private restore endpoint.

    This entry point is intentionally separate from normal first boot. The
    caller must obtain the literal endpoint from the operation-owned Docker
    network; arbitrary names and public addresses remain rejected.
    """
    if apply is not True:
        raise OpenVikingBootstrapError("OpenViking provisioning requires apply")
    if not isinstance(instance_id, str) or not _INSTANCE_ID.fullmatch(instance_id):
        raise OpenVikingBootstrapError("Instance identity is invalid")
    private = _private_json(instance_root / "config" / PERSONAL_SECRET_FILE)
    environment = private.get("environment")
    if not isinstance(environment, dict):
        raise OpenVikingBootstrapError("Personal secret environment is invalid")
    root_key = environment.get("OC_OPENVIKING_ROOT_API_KEY")
    account_seed = environment.get("OC_OPENVIKING_ACCOUNT_SEED")
    if (
        not isinstance(root_key, str)
        or len(root_key) < 48
        or not isinstance(account_seed, str)
        or len(account_seed) < 48
    ):
        raise OpenVikingBootstrapError("OpenViking bootstrap credentials are invalid")
    server = _private_json(instance_root / "config" / "openviking.json").get("server")
    if not isinstance(server, dict) or server.get("root_api_key") != root_key:
        raise OpenVikingBootstrapError("OpenViking root credential does not match server config")

    base = _endpoint(endpoint, expected=endpoint)
    account_id = "contextoctopus-" + instance_id
    user_id = "contextoctopus"
    status, document = _post(base, "/api/v1/admin/accounts", root_key, {
        "account_id": account_id,
        "admin_user_id": user_id,
        "seed": account_seed,
    })
    operation = "created"
    if status != 200:
        status, document = _post(
            base,
            f"/api/v1/admin/accounts/{account_id}/users/{user_id}/key",
            root_key,
            {"seed": account_seed},
        )
        operation = "rotated"
    key = _user_key(status, document)
    _write_private(instance_root / "config" / OPENVIKING_CLIENT_FILE, {
        "schema": OPENVIKING_CLIENT_SCHEMA,
        "account_id": account_id,
        "user_id": user_id,
        "api_key": key,
    })
    return {
        "schema": "contextoctopus.openviking-bootstrap/1",
        "ok": True,
        "operation": operation,
        "account_id": account_id,
        "user_id": user_id,
        "credential_disclosed": False,
    }


def load_openviking_client(instance_root: Path) -> str:
    document = _private_json(instance_root / "config" / OPENVIKING_CLIENT_FILE)
    key = document.get("api_key")
    if (
        document.get("schema") != OPENVIKING_CLIENT_SCHEMA
        or not isinstance(document.get("account_id"), str)
        or not isinstance(document.get("user_id"), str)
        or not isinstance(key, str)
        or len(key) < 32
    ):
        raise OpenVikingBootstrapError("OpenViking client state is invalid")
    return key


def main() -> int:
    root = Path(os.environ.get("CONTEXTOCTOPUS_INSTANCE_ROOT", ""))
    endpoint = os.environ.get("OC_OPENVIKING_URL", "")
    instance_id = os.environ.get("OC_TENANT_ID", "")
    try:
        mode = os.environ.get("OC_OPENVIKING_BOOTSTRAP_MODE", "live")
        if mode == "live":
            result = provision_openviking(root, endpoint, instance_id=instance_id, apply=True)
        elif mode == "isolated":
            result = provision_isolated_openviking(
                root, endpoint, instance_id=instance_id, apply=True,
            )
        else:
            raise OpenVikingBootstrapError("OpenViking bootstrap mode is invalid")
    except (OpenVikingBootstrapError, RuntimeError, ValueError) as error:
        print(json.dumps({
            "schema": "contextoctopus.openviking-bootstrap/1",
            "ok": False,
            "reason": (
                str(error)
                if isinstance(error, OpenVikingBootstrapError)
                else "OpenViking account provisioning failed"
            ),
        }, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
