#!/usr/bin/env python3
"""Archived pre-separation Information env mutator; execution remains disabled."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from typing import Callable

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from hermes.compat.ops.provision_notebook import _render, _values  # noqa: E402


SELECTORS = ["information", "team", "goal", "project", "work", "notebook", "memory"]


def _atomic_write(path: Path, payload: str, mode: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + ".information-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def provision(
    env_file: Path,
    *,
    secret_factory: Callable[[], str] = lambda: secrets.token_hex(24),
    template: Path = ROOT / "hermes/instances/information/config.example.yaml",
) -> dict[str, object]:
    raise RuntimeError("Legacy provisioning disabled: supply an existing ordinary OC identity in the independent Hermes mock env")
    lines = env_file.read_text(encoding="utf-8").splitlines()
    current = _values(lines)
    model_key = current.get("OC_CRON_MODEL_API_KEY", "")
    model_name = current.get("OC_CRON_MODEL", "tc-code")
    model_base_url = current.get("OC_CRON_MODEL_BASE_URL", "http://cli-proxy-api:8317/v1")
    storage_root = Path(current.get("OC_STORAGE_ROOT", ""))
    if not model_key:
        raise RuntimeError("OC_CRON_MODEL_API_KEY is required for model-key reuse")
    if not storage_root.is_absolute():
        raise RuntimeError("OC_STORAGE_ROOT must be absolute")

    hermes_key = current.get("OC_INFORMATION_HERMES_KEY") or secret_factory()
    information_token = current.get("OC_INFORMATION_TOKEN") or secret_factory()
    try:
        token_entries = json.loads(current.get("OC_APP_TOKENS_JSON", "{}"))
    except (TypeError, ValueError) as error:
        raise RuntimeError("OC_APP_TOKENS_JSON is invalid") from error
    if not isinstance(token_entries, dict):
        raise RuntimeError("OC_APP_TOKENS_JSON must be an object")
    token_entries[information_token] = {
        "subject": "information-hermes",
        "scopes": ["oc:mcp"],
        "claims": {
            "credential_kind": "hand",
            "roles": ["hand"],
            "permissions": ["information.manage"],
            "contexture_select": SELECTORS,
        },
    }

    state_root = Path(current.get("OC_INFORMATION_STATE_ROOT") or (
        storage_root / "providers" / "hermes-information"
    ))
    uid = current.get("OC_INFORMATION_UID") or current.get("UID") or str(os.getuid())
    gid = current.get("OC_INFORMATION_GID") or current.get("GID") or str(os.getgid())
    updates = {
        "OC_INFORMATION_HERMES_URL": "http://information-hermes:8646",
        "OC_INFORMATION_HERMES_KEY": hermes_key,
        "OC_INFORMATION_TOKEN": information_token,
        "OC_INFORMATION_STATE_ROOT": os.fspath(state_root),
        "OC_INFORMATION_UID": uid,
        "OC_INFORMATION_GID": gid,
        "OC_INFORMATION_HERMES_PORT": current.get("OC_INFORMATION_HERMES_PORT", "8646"),
        "OC_APP_TOKENS_JSON": json.dumps(
            token_entries, ensure_ascii=True, separators=(",", ":")
        ),
    }
    _atomic_write(env_file, _render(lines, updates), env_file.stat().st_mode & 0o777)

    profile = yaml.safe_load(template.read_text(encoding="utf-8")) or {}
    profile["model"] = {
        "default": model_name,
        "provider": "custom",
        "base_url": model_base_url,
        "api_key": "${HERMES_MODEL_API_KEY}",
    }
    home = state_root / "home"
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(home, 0o700)
    _atomic_write(
        home / "config.yaml",
        yaml.safe_dump(profile, allow_unicode=True, sort_keys=False),
        0o600,
    )
    _atomic_write(home / ".env", f"HERMES_MODEL_API_KEY={model_key}\n", 0o600)
    (state_root / "workspaces").mkdir(parents=True, exist_ok=True, mode=0o700)
    rsshub_state = storage_root / "providers" / "rsshub-poller"
    rsshub_state.mkdir(parents=True, exist_ok=True, mode=0o700)
    feeds = rsshub_state / "feeds.yaml"
    if not feeds.exists():
        _atomic_write(feeds, "feeds: []\n", 0o600)
    return {
        "env_file": os.fspath(env_file),
        "state_root": os.fspath(state_root),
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
