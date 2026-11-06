"""Explicit Hermes Home MCP registration, independent of OC Distribution."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlparse

import yaml


def registration(endpoint: str, *, token_env: str = "OC_TOKEN") -> dict:
    parsed = urlparse(endpoint)
    if (parsed.scheme not in {"http", "https"} or not parsed.netloc
            or parsed.username or parsed.password or parsed.query or parsed.fragment):
        raise ValueError("supply a public MCP HTTP(S) endpoint without embedded credentials")
    if not token_env.isidentifier():
        raise ValueError("token environment name must be an identifier")
    return {"url": endpoint, "headers": {"Authorization": "Bearer ${" + token_env + "}"},
            "tools": {"prompts": False, "resources": False}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--endpoint", required=True, help="exact public MCP endpoint, including /mcp")
    parser.add_argument("--name", default="oc-app")
    parser.add_argument("--token-env", default="OC_TOKEN")
    parser.add_argument("--yes", action="store_true", help="otherwise print a credential-free preview")
    args = parser.parse_args()
    server = registration(args.endpoint, token_env=args.token_env)
    if not args.name or not all(c.isalnum() or c in "-_" for c in args.name):
        parser.error("invalid server name")
    if not args.yes:
        print(json.dumps({"mcp_servers": {args.name: server}}, indent=2)); return
    path = args.home / "config.yaml"
    if args.home.is_symlink() or path.is_symlink():
        raise ValueError("refuse symlink config")
    current = yaml.safe_load(path.read_text()) or {} if path.exists() else {}
    if not isinstance(current, dict):
        raise ValueError("config must be a mapping")
    servers = current.setdefault("mcp_servers", {})
    if not isinstance(servers, dict):
        raise ValueError("mcp_servers must be a mapping")
    if args.name in servers and servers[args.name] != server:
        raise ValueError("registration already exists with different content; no overwrite")
    servers[args.name] = server
    args.home.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name("config.yaml.hermes-client.tmp")
    with temporary.open("x", encoding="utf-8") as stream:
        os.chmod(temporary, 0o600)
        yaml.safe_dump(current, stream, sort_keys=False)
    os.replace(temporary, path)
    print("registered public MCP; user Home and unrelated config retained")


if __name__ == "__main__":
    main()