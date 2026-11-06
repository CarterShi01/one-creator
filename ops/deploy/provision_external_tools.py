#!/usr/bin/env python3
"""Provision OC-to-agentgateway and Cointent credentials without logging them."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from typing import Callable, TextIO


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ops.deploy.env_file import render, values  # noqa: E402


def _atomic_write(path: Path, payload: str, mode: int) -> None:
    descriptor, temporary = tempfile.mkstemp(
        prefix=path.name + ".external-tools-", dir=path.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _secret_from_stdin(stream: TextIO) -> str:
    value = stream.read().strip()
    if len(value) < 20 or any(character.isspace() for character in value):
        raise RuntimeError("Cointent MCP token must be one non-whitespace secret of 20+ characters")
    return value


def provision(
    env_file: Path,
    *,
    cointent_token: str,
    secret_factory: Callable[[], str] = lambda: secrets.token_hex(32),
) -> dict[str, object]:
    lines = env_file.read_text(encoding="utf-8").splitlines()
    current = values(lines)
    gateway_token = current.get("OC_GATEWAY_TOKEN") or secret_factory()
    if len(gateway_token) < 20 or any(character.isspace() for character in gateway_token):
        raise RuntimeError("OC_GATEWAY_TOKEN must be one non-whitespace secret of 20+ characters")
    if len(cointent_token) < 20 or any(character.isspace() for character in cointent_token):
        raise RuntimeError("COINTENT_MCP_TOKEN must be one non-whitespace secret of 20+ characters")

    payload = render(lines, {
        "OC_GATEWAY_TOKEN": gateway_token,
        "COINTENT_MCP_TOKEN": cointent_token,
    }, heading="External tool gateway credentials (provisioned by ops).")
    _atomic_write(env_file, payload, env_file.stat().st_mode & 0o777)
    return {
        "env_file": os.fspath(env_file),
        "gateway_token_created": "OC_GATEWAY_TOKEN" not in current,
        "cointent_token_installed": True,
        "secret_values_logged": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument(
        "--cointent-token-stdin",
        action="store_true",
        help="read the Cointent MCP token from stdin without echoing it",
    )
    options = parser.parse_args()
    if not options.cointent_token_stdin:
        parser.error("--cointent-token-stdin is required")
    result = provision(
        options.env_file.resolve(),
        cointent_token=_secret_from_stdin(sys.stdin),
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
