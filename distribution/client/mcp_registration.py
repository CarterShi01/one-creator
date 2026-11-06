"""Add a generic MCP Hand to an enrolled Client without re-running bootstrap."""

from __future__ import annotations

import argparse
import json
import secrets
import sys
import urllib.error
import urllib.request
from pathlib import Path

from .connection import ConnectionRegistry
from .state.layout import ClientLayout, atomic_private_write, credential_lock


def _read(path: Path) -> dict | list:
    if path.is_symlink() or path.stat().st_mode & 0o077:
        raise RuntimeError("Client registration state must be private and not a symlink")
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, value: dict | list) -> None:
    atomic_private_write(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _issue(registry: ConnectionRegistry, pending: Path) -> dict:
    """Journal before signing; never silently reissue an ambiguous request."""
    endpoint = registry.endpoint(allow_environment=False)
    manager = registry.token("client-device", allow_legacy=False, allow_environment=False)
    if pending.exists():
        saved = _read(pending)
        if (not isinstance(saved, dict) or saved.get("endpoint") != endpoint
                or saved.get("schema") != "oc.mcp-registration-pending/1"):
            raise RuntimeError("MCP registration journal does not match this Client")
        if not isinstance(saved.get("token"), str) or not saved["token"].strip():
            raise RuntimeError("Previous MCP issuance is uncertain; inspect/revoke its label before retrying")
        return saved
    saved = {
        "schema": "oc.mcp-registration-pending/1", "endpoint": endpoint,
        "label": "mcp-" + secrets.token_hex(12),
    }
    _write(pending, saved)
    request = urllib.request.Request(
        endpoint + "/v1/account/hands", method="POST",
        data=json.dumps({"label": saved["label"], "engine": "mcp"}).encode(),
        headers={"Authorization": "Bearer " + manager, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.build_opener(_NoRedirect()).open(request, timeout=20) as response:
            result = json.loads(response.read())
    except urllib.error.HTTPError as error:
        if error.code in {400, 401, 403, 404, 405, 422}:
            pending.unlink()
        raise RuntimeError(f"MCP Hand registration failed (HTTP {error.code})") from None
    except (OSError, ValueError):
        raise RuntimeError("MCP Hand registration failed; private recovery journal retained") from None
    if (not isinstance(result, dict) or result.get("ok") is not True
            or result.get("kind") != "hand" or result.get("engine") != "mcp"
            or result.get("label") != saved["label"]
            or not isinstance(result.get("token"), str) or not result["token"].strip()):
        raise RuntimeError("MCP issuance returned an invalid response; private journal retained")
    saved["token"] = result["token"]
    _write(pending, saved)
    return saved


def register(*, layout: ClientLayout | None = None, command: str | None = None,
             arguments: list[str] | None = None, previous_transport: dict | None = None) -> dict:
    selected = layout or ClientLayout.resolve()
    registry = ConnectionRegistry(selected)
    # Check enrollment before creating anything or using an ambient credential.
    registry.token("client-device", allow_legacy=False, allow_environment=False)
    transport = {
        "type": "stdio", "command": command or str(Path.home() / ".local/bin/oc"),
        "args": arguments if arguments is not None else ["mcp", "proxy", "--hand", "mcp"],
    }
    declaration = {"schema": "oc.host-mcp-registration/1", "name": "oc-app", "transport": transport}
    with credential_lock(selected):
        registry.token("client-device", allow_legacy=False, allow_environment=False)
        index_path = selected.root / "credentials/index.json"
        targets_path = selected.root / "targets.json"
        contract = selected.root / "mcp-registration.json"
        pending = selected.root / "credentials/mcp-registration-pending.json"
        index, targets = _read(index_path), _read(targets_path)
        if (not isinstance(index, dict) or index.get("schema") != "oc.client-credentials/1"
                or not isinstance(index.get("credentials"), dict)
                or not isinstance(targets, list) or not all(isinstance(t, str) for t in targets)):
            raise RuntimeError("Invalid Client index or targets; refusing to replace existing state")
        replace_contract = False
        if contract.exists() and _read(contract) != declaration:
            existing_contract = _read(contract)
            if previous_transport is None or existing_contract.get("transport") != previous_transport:
                raise RuntimeError("Existing MCP declaration differs; refusing to overwrite it")
            replace_contract = True
        rows = index["credentials"]
        credential = registry.credential_path("mcp")
        existing = rows.get("mcp")
        if existing is not None and not pending.exists():
            if not isinstance(existing, dict) or existing.get("kind") != "hand" or not existing.get("label"):
                raise RuntimeError("Invalid existing MCP credential index")
            registry.token("mcp", allow_legacy=False, allow_environment=False)
        else:
            if credential.exists() and not pending.exists():
                raise RuntimeError("Unindexed MCP credential exists; refusing to overwrite it")
            saved = _issue(registry, pending)
            row = {"kind": "hand", "label": saved["label"]}
            if existing is not None and existing != row:
                raise RuntimeError("MCP credential index conflicts with recovery journal")
            atomic_private_write(credential, (saved["token"] + "\n").encode())
            rows["mcp"] = row
            _write(index_path, index)
        if "mcp" not in targets:
            _write(targets_path, [*targets, "mcp"])
        if not contract.exists() or replace_contract:
            _write(contract, declaration)
        pending.unlink(missing_ok=True)
    return declaration


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="oc mcp register")
    parser.parse_args(argv)
    try:
        print(json.dumps(register(), ensure_ascii=False, indent=2))
    except (OSError, ValueError, RuntimeError) as error:
        detail = str(error) if isinstance(error, RuntimeError) else "Check private Client state and authorization."
        print("MCP registration failed; existing Hands preserved. " + detail, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())