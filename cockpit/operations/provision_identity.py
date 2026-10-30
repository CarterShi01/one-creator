#!/usr/bin/env python3
"""Atomically provision WorkOS identity configuration without echoing secrets."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
import tempfile
from pathlib import Path


PUBLIC_KEYS = (
    "OC_IDENTITY_PROVIDER",
    "OC_IDENTITY_ISSUER",
    "OC_IDENTITY_ASSERTION_SECRET",
    "WORKOS_CLIENT_ID",
    "WORKOS_API_KEY",
    "WORKOS_REDIRECT_URI",
    "WORKOS_LOGOUT_RETURN_URI",
)
ACCOUNT_KEYS = (
    "OC_IDENTITY_ISSUER",
    "OC_IDENTITY_ASSERTION_SECRET",
)


def _render(lines: list[str], values: dict[str, str]) -> str:
    pending = dict(values)
    rendered: list[str] = []
    for line in lines:
        name = line.split("=", 1)[0].strip() if "=" in line else ""
        if name in pending:
            rendered.append(f"{name}={pending.pop(name)}")
        else:
            rendered.append(line)
    if pending and rendered and rendered[-1] != "":
        rendered.append("")
    for name in values:
        if name in pending:
            rendered.append(f"{name}={pending[name]}")
    return "\n".join(rendered).rstrip() + "\n"


def _atomic_write(path: Path, content: str, mode: int) -> None:
    descriptor, raw = tempfile.mkstemp(prefix=path.name + ".identity-", dir=path.parent)
    temporary = Path(raw)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.chmod(mode)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def provision(path: Path, payload: dict[str, object], *, account_only: bool = False) -> dict:
    allowed = ACCOUNT_KEYS if account_only else PUBLIC_KEYS
    values = {name: str(payload.get(name) or "").strip() for name in allowed}
    if set(payload) - set(allowed):
        raise ValueError("unsupported_identity_setting")
    if len(values["OC_IDENTITY_ASSERTION_SECRET"].encode()) < 32:
        raise ValueError("identity_assertion_secret_too_short")
    issuer = values["OC_IDENTITY_ISSUER"]
    if not issuer.startswith("https://"):
        raise ValueError("invalid_identity_issuer")
    if not account_only:
        if values["OC_IDENTITY_PROVIDER"] != "workos":
            raise ValueError("invalid_identity_provider")
        if not values["WORKOS_CLIENT_ID"].startswith("client_"):
            raise ValueError("invalid_workos_client_id")
        if not values["WORKOS_API_KEY"].startswith("sk_"):
            raise ValueError("invalid_workos_api_key")
        for name in ("WORKOS_REDIRECT_URI", "WORKOS_LOGOUT_RETURN_URI"):
            if not values[name].startswith("https://"):
                raise ValueError("invalid_workos_uri")
    if not path.is_file():
        raise ValueError("environment_file_not_found")
    mode = stat.S_IMODE(path.stat().st_mode)
    _atomic_write(path, _render(path.read_text(encoding="utf-8").splitlines(), values), mode)
    return {
        "ok": True,
        "env_file": os.fspath(path),
        "configured": list(allowed),
        "secret_values_returned": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--account-only", action="store_true")
    options = parser.parse_args()
    raw = json.load(sys.stdin)
    if not isinstance(raw, dict):
        raise SystemExit("identity configuration must be a JSON object")
    try:
        result = provision(options.env_file.resolve(), raw, account_only=options.account_only)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
