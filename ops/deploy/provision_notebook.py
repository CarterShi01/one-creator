#!/usr/bin/env python3
"""Provision the dedicated Notebook Hermes entries in an existing OC env file."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import secrets
import tempfile
from typing import Callable


SELECTORS = ["notebook", "team/notebook-editor"]


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def _values(lines: list[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in lines:
        raw = line.removeprefix("export ")
        if "=" not in raw or raw.lstrip().startswith("#"):
            continue
        name, value = raw.split("=", 1)
        if name.strip():
            result[name.strip()] = _unquote(value)
    return result


def _render(lines: list[str], updates: dict[str, str]) -> str:
    pending = dict(updates)
    rendered: list[str] = []
    for line in lines:
        raw = line.removeprefix("export ")
        name = raw.split("=", 1)[0].strip() if "=" in raw else ""
        if name in pending:
            rendered.append(f"{name}={pending.pop(name)}")
        else:
            rendered.append(line)
    if pending:
        if rendered and rendered[-1]:
            rendered.append("")
        rendered.append("# Dedicated Notebook Hermes (provisioned by ops).")
        rendered.extend(f"{name}={value}" for name, value in pending.items())
    return "\n".join(rendered).rstrip() + "\n"


def provision(
    env_file: Path,
    *,
    secret_factory: Callable[[], str] = lambda: secrets.token_hex(24),
) -> dict[str, object]:
    # Legacy registry mutation is forbidden for an independently deployed mock.
    # Keep helpers for callers, but fail before reading credentials or writing OC env.
    raise RuntimeError("Legacy provisioning disabled: supply an existing ordinary OC identity in the independent Hermes mock env")
    lines = env_file.read_text(encoding="utf-8").splitlines()
    current = _values(lines)
    model_key = current.get("OC_CRON_MODEL_API_KEY", "")
    storage_root = Path(current.get("OC_STORAGE_ROOT", ""))
    if not model_key:
        raise RuntimeError("OC_CRON_MODEL_API_KEY is required for model-key reuse")
    if not storage_root.is_absolute():
        raise RuntimeError("OC_STORAGE_ROOT must be absolute")

    hermes_key = current.get("OC_NOTEBOOK_HERMES_KEY") or secret_factory()
    notebook_token = current.get("OC_NOTEBOOK_TOKEN") or secret_factory()
    try:
        token_entries = json.loads(current.get("OC_APP_TOKENS_JSON", "{}"))
    except (TypeError, ValueError) as error:
        raise RuntimeError("OC_APP_TOKENS_JSON is invalid") from error
    if not isinstance(token_entries, dict):
        raise RuntimeError("OC_APP_TOKENS_JSON must be an object")
    token_entries[notebook_token] = {
        "subject": "notebook-hermes",
        "scopes": ["oc:mcp"],
        "claims": {
            "credential_kind": "hand",
            "roles": ["hand"],
            "contexture_select": SELECTORS,
        },
    }
    updates = {
        "OC_NOTEBOOK_HERMES_URL": "http://notebook-hermes:8647",
        "OC_NOTEBOOK_HERMES_KEY": hermes_key,
        "OC_NOTEBOOK_TOKEN": notebook_token,
        "OC_NOTEBOOK_MODEL_API_KEY": model_key,
        "OC_NOTEBOOK_MODEL": current.get("OC_CRON_MODEL", "tc-code"),
        "OC_NOTEBOOK_MODEL_BASE_URL": current.get(
            "OC_CRON_MODEL_BASE_URL", "http://cli-proxy-api:8317/v1"
        ),
        "OC_NOTEBOOK_HERMES_STATE_ROOT": os.fspath(
            storage_root / "providers" / "hermes-notebook"
        ),
        "OC_NOTEBOOK_HERMES_UID": current.get("OC_TEAM_UID") or str(os.getuid()),
        "OC_NOTEBOOK_HERMES_GID": current.get("OC_TEAM_GID") or str(os.getgid()),
        "OC_NOTEBOOK_HERMES_PORT": current.get("OC_NOTEBOOK_HERMES_PORT", "8647"),
        "OC_APP_TOKENS_JSON": json.dumps(
            token_entries, ensure_ascii=True, separators=(",", ":")
        ),
    }
    payload = _render(lines, updates)
    mode = env_file.stat().st_mode & 0o777
    descriptor, temporary = tempfile.mkstemp(
        prefix=env_file.name + ".notebook-", dir=env_file.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, env_file)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return {
        "env_file": os.fspath(env_file),
        "model_key_reused": True,
        "selectors": SELECTORS,
        "token_registered": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, required=True)
    options = parser.parse_args()
    result = provision(options.env_file.resolve())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
