"""Validate private instance input and render a Compose interpolation file."""

from __future__ import annotations

import json
import os
import re
import secrets
import stat
from pathlib import Path
from typing import Any

from jsonschema import exceptions, validators

from deployment.release import Release

CONFIG_SCHEMA = "contextoctopus.instance-config/1"
_ENVIRONMENT_NAME = re.compile(r"[A-Z][A-Z0-9_]{0,127}")
_DENIED_NAMES = frozenset({"HOME", "PATH", "PYTHONPATH", "PYTHONHOME"})
RUNTIME_OWNED_NAMES = frozenset({
    "CONTEXTOCTOPUS_CONFIG_ROOT",
    "CONTEXTOCTOPUS_DATA_ROOT",
    "CONTEXTOCTOPUS_EDGE_IMAGE",
    "CONTEXTOCTOPUS_INSTANCE_ID",
    "CONTEXTOCTOPUS_INSTANCE_KEY_THUMBPRINT",
    "CONTEXTOCTOPUS_INSTANCE_ROOT",
    "CONTEXTOCTOPUS_KANBOARD_IMAGE",
    "CONTEXTOCTOPUS_OC_APP_IMAGE",
    "CONTEXTOCTOPUS_OMNIGENT_IMAGE",
    "CONTEXTOCTOPUS_PANEL_IMAGE",
    "CONTEXTOCTOPUS_POSTGRES_IMAGE",
    "CONTEXTOCTOPUS_RELEASE_VERSION",
    "CONTEXTOCTOPUS_RUNTIME_GID",
    "CONTEXTOCTOPUS_RUNTIME_UID",
    "CONTEXTOCTOPUS_WORK_AUTOMATION_IMAGE",
    "OC_ACCOUNT_SESSION_SECRET",
    "OC_AUTOMATION_TEAM_TOKEN",
    "OC_IDENTITY_ASSERTION_SECRET",
    "OC_KANBOARD_API_TOKEN",
    "OC_OMNIGENT_MACHINE_CLIENT_SECRET",
    "OC_OMNIGENT_MACHINE_CLIENT_SECRET_HASH",
    "OC_OMNIGENT_OIDC_CLIENT_SECRET",
    "OC_OMNIGENT_OIDC_COOKIE_SECRET",
    "OC_OMNIGENT_POSTGRES_PASSWORD",
    "OC_OIDC_SIGNING_PRIVATE_KEY_B64",
    "OC_PLAN_ENFORCED",
    "OC_PREFECT_POSTGRES_PASSWORD",
})
_DENIED_PREFIXES = ("COMPOSE_", "DOCKER_")
_MAX_CONFIG_BYTES = 1024 * 1024
PERSONAL_IMAGE_NAMES = frozenset({
    "edge", "oc-app", "kanboard", "omnigent", "postgres",
    "work-automation",
})
# Personal releases published before the Panel moved into OC App also carried
# a ``panel`` image. Installed releases of that shape remain recoverable:
# rollback, restore and maintenance must still recognise and configure them.
LEGACY_PERSONAL_IMAGE_NAMES = PERSONAL_IMAGE_NAMES | {"panel"}


class ConfigError(ValueError):
    """Private configuration is invalid; values are never included in errors."""


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ConfigError("duplicate configuration key")
        result[key] = value
    return result


def load_config(path: Path, release: Release) -> dict[str, str]:
    if not path.is_absolute():
        raise ConfigError("configuration path must be absolute")
    try:
        info = path.lstat()
        if not (
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.geteuid()
            and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_size <= _MAX_CONFIG_BYTES
        ):
            raise ConfigError("configuration must be an owner-only single-link regular file")
        document = json.loads(path.read_bytes(), object_pairs_hook=_pairs)
        schema = json.loads(release.config_schema_path.read_bytes(), object_pairs_hook=_pairs)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ConfigError("configuration or schema is unreadable") from error
    if not isinstance(document, dict) or set(document) != {"schema", "environment"}:
        raise ConfigError("invalid configuration fields")
    if document.get("schema") != CONFIG_SCHEMA or not isinstance(document.get("environment"), dict):
        raise ConfigError("invalid configuration schema or environment")
    try:
        validator = validators.validator_for(schema)
        validator.check_schema(schema)
        validator(schema).validate(document)
    except exceptions.SchemaError as error:
        raise ConfigError("release configuration schema is invalid") from error
    except exceptions.ValidationError as error:
        raise ConfigError("configuration does not satisfy the release schema") from error
    environment = document["environment"]
    for name, value in environment.items():
        if not isinstance(name, str) or not _ENVIRONMENT_NAME.fullmatch(name):
            raise ConfigError("invalid environment name")
        if name in _DENIED_NAMES or name in RUNTIME_OWNED_NAMES or name.startswith(_DENIED_PREFIXES):
            raise ConfigError("environment name can control the installer")
        if not isinstance(value, str):
            raise ConfigError("environment values must be strings")
        if any(ord(character) < 32 or ord(character) == 127 for character in value):
            raise ConfigError("environment value contains a control character")
    return environment


def runtime_owned_environment(
    instance_root: Path,
    *,
    instance_id: str,
    instance_key_thumbprint: str,
) -> dict[str, str]:
    """Render product-owned values identically across install/update/rollback."""
    return {
        "CONTEXTOCTOPUS_CONFIG_ROOT": str(instance_root / "config"),
        "CONTEXTOCTOPUS_DATA_ROOT": str(instance_root / "data"),
        "CONTEXTOCTOPUS_INSTANCE_ID": instance_id,
        "CONTEXTOCTOPUS_INSTANCE_KEY_THUMBPRINT": instance_key_thumbprint,
        "CONTEXTOCTOPUS_INSTANCE_ROOT": str(instance_root),
        "CONTEXTOCTOPUS_RUNTIME_GID": str(os.getegid()),
        "CONTEXTOCTOPUS_RUNTIME_UID": str(os.geteuid()),
        "OC_PLAN_ENFORCED": "1",
    }


def release_owned_environment(release: Release) -> dict[str, str]:
    """Derive immutable image and version inputs from the verified release, never user input."""
    names = {
        "edge": "CONTEXTOCTOPUS_EDGE_IMAGE",
        "kanboard": "CONTEXTOCTOPUS_KANBOARD_IMAGE",
        "oc-app": "CONTEXTOCTOPUS_OC_APP_IMAGE",
        "omnigent": "CONTEXTOCTOPUS_OMNIGENT_IMAGE",
        "panel": "CONTEXTOCTOPUS_PANEL_IMAGE",
        "postgres": "CONTEXTOCTOPUS_POSTGRES_IMAGE",
        "work-automation": "CONTEXTOCTOPUS_WORK_AUTOMATION_IMAGE",
    }
    environment = {
        names[image["name"]]: image["reference"]
        for image in release.images
        if image["name"] in names
    }
    # The product version OC App reports on /v1/server-info.
    environment["CONTEXTOCTOPUS_RELEASE_VERSION"] = release.version
    return environment


def is_full_personal_release(release: Release) -> bool:
    """Identify the closed Personal release contract (current or legacy Panel shape)."""
    return (
        {image["name"] for image in release.images} in (PERSONAL_IMAGE_NAMES, LEGACY_PERSONAL_IMAGE_NAMES)
        and set(release.recovery_owners) == {"personal-instance"}
    )


def personal_snapshot_consistency(release: Release) -> str:
    """Name the exact closed service set paused for a Personal snapshot."""
    if not is_full_personal_release(release):
        raise ConfigError("snapshot consistency requires a full Personal release")
    if any(image.get("name") == "panel" for image in release.images):
        return "all-nine-services-source-stopped"
    return "all-eight-services-source-stopped"


def render_environment(environment: dict[str, str]) -> bytes:
    lines = []
    for name in sorted(environment):
        value = (
            environment[name]
            .replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("$", "$$")
        )
        lines.append(f'{name}="{value}"\n')
    return "".join(lines).encode()


def write_environment(
    path: Path,
    environment: dict[str, str],
    *,
    replace: bool = False,
    apply: bool = False,
) -> None:
    if apply is not True:
        raise ConfigError("environment write requires apply")
    payload = render_environment(environment)
    if path.exists() or path.is_symlink():
        try:
            info = path.lstat()
            existing = path.read_bytes()
        except OSError as error:
            raise ConfigError("existing environment file is unreadable") from error
        safe_existing = (
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.geteuid()
            and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600
        )
        if not safe_existing:
            raise ConfigError("existing environment file conflicts with requested configuration")
        if existing == payload:
            return
        if not replace:
            raise ConfigError("existing environment file conflicts with requested configuration")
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
            raise ConfigError("environment file cannot be replaced") from error
        finally:
            if temporary.exists():
                temporary.unlink()
        return
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(path, 0o600, follow_symlinks=False)
    except OSError as error:
        raise ConfigError("environment file cannot be created") from error


def write_private_config(
    path: Path,
    environment: dict[str, str],
    *,
    replace: bool = False,
    apply: bool = False,
) -> None:
    """Persist the canonical secret-bearing input for future release checks."""
    if apply is not True:
        raise ConfigError("private configuration write requires apply")
    document = {"schema": CONFIG_SCHEMA, "environment": environment}
    payload = (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
    if path.exists() or path.is_symlink():
        try:
            info = path.lstat()
            existing = path.read_bytes()
        except OSError as error:
            raise ConfigError("existing private configuration is unreadable") from error
        safe_existing = (
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.geteuid()
            and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600
        )
        if not safe_existing:
            raise ConfigError("existing private configuration conflicts with requested input")
        if existing == payload:
            return
        if not replace:
            raise ConfigError("existing private configuration conflicts with requested input")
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
            raise ConfigError("private configuration cannot be replaced") from error
        finally:
            if temporary.exists():
                temporary.unlink()
        return
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(path, 0o600, follow_symlinks=False)
    except OSError as error:
        raise ConfigError("private configuration cannot be created") from error
