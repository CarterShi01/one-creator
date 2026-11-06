"""Explicit legacy MCP-key removal only; never remove a Hermes Home or its data."""
import argparse
import json
import os
from pathlib import Path

import yaml


def remove(home: Path, ledger: dict, *, confirm: bool = False) -> dict:
    if ledger.get("target") != "hermes":
        raise ValueError("requires an explicit legacy Hermes ledger")
    path = home / "config.yaml"
    if path.is_symlink(): raise ValueError("refuse symlink config")
    current = yaml.safe_load(path.read_text()) or {} if path.exists() else {}
    expected = (ledger.get("managed_config") or {}).get("mcp_servers") or {}
    actual = current.get("mcp_servers") or {}
    names = [name for name, value in expected.items() if actual.get(name) == value]
    if confirm and names:
        backup = path.with_name("config.yaml.before-legacy-uninstall")
        with backup.open("xb") as stream:
            os.chmod(backup, 0o600); stream.write(path.read_bytes())
        for name in names: actual.pop(name)
        if not actual: current.pop("mcp_servers", None)
        temporary = path.with_name("config.yaml.legacy-uninstall.tmp")
        with temporary.open("x", encoding="utf-8") as stream:
            os.chmod(temporary, 0o600); yaml.safe_dump(current, stream, sort_keys=False)
        os.replace(temporary, path)
    return {"matching_mcp_keys": names, "applied": confirm,
            "home_retained": True, "ledger_retained": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args()
    print(json.dumps(remove(args.home, json.loads(args.state.read_text()), confirm=args.yes)))


if __name__ == "__main__": main()