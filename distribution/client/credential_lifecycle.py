"""Revoke workload credentials and update their private desired-state index."""

from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .connection import ConnectionRegistry
from .state import ClientLayout
from .state.layout import atomic_private_write, credential_lock


def _index(layout: ClientLayout) -> dict:
    path = layout.root / "credentials" / "index.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schema") != "oc.client-credentials/1":
        raise ValueError("unsupported Client credential index")
    return value


def _path(layout: ClientLayout, subject: str) -> Path:
    if subject.startswith("architecture/"):
        return ConnectionRegistry(layout).credential_path(
            subject.partition("/")[2], surface="architecture"
        )
    return ConnectionRegistry(layout).credential_path(subject)


def revoke(subject: str, *, layout: ClientLayout | None = None) -> dict:
    selected = (layout or ClientLayout.resolve()).ensure()
    with credential_lock(selected):
        return _revoke(subject, selected)


def _revoke(subject: str, selected: ClientLayout) -> dict:
    if subject in {"mcp", "client-device"} and (
        selected.root / "credentials/mcp-registration-pending.json"
    ).exists():
        raise RuntimeError("MCP registration is pending; resume or resolve issuance before leaving")
    value = _index(selected)
    row = (value.get("credentials") or {}).get(subject)
    if not isinstance(row, dict):
        _forget_target(selected, subject)
        return {"ok": True, "subject": subject, "state": "absent"}
    manager = ConnectionRegistry(selected).token(
        "client-device", allow_legacy=False, allow_environment=False,
    )
    kind, label = str(row.get("kind") or ""), str(row.get("label") or "")
    url = (ConnectionRegistry(selected).endpoint(allow_environment=False) + "/v1/account/credentials/"
           + urllib.parse.quote(kind, safe="") + "/" + urllib.parse.quote(label, safe=""))
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + manager},
                                     method="DELETE")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        # A gateway that did not forward the call proves nothing was revoked.
        if error.code != 404 or error.headers.get("x-oc-gateway") == "not-forwarded":
            raise RuntimeError(f"credential revocation failed ({error.code})") from error
        result = {"ok": True, "already_revoked": True}
    credential = _path(selected, subject)
    try:
        credential.unlink()
    except FileNotFoundError:
        pass
    value["credentials"].pop(subject, None)
    atomic_private_write(selected.root / "credentials" / "index.json",
                         (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())
    _forget_target(selected, subject)
    return {"ok": True, "subject": subject, "state": "revoked", **result}


def _forget_target(layout: ClientLayout, subject: str) -> None:
    path = layout.root / "targets.json"
    if not path.exists():
        return
    targets = json.loads(path.read_text(encoding="utf-8"))
    if subject in targets:
        atomic_private_write(path, (json.dumps([t for t in targets if t != subject]) + "\n").encode())


def revoke_all(*, layout: ClientLayout | None = None) -> list[dict]:
    selected = (layout or ClientLayout.resolve()).ensure()
    with credential_lock(selected):
        if (selected.root / "credentials/mcp-registration-pending.json").exists():
            raise RuntimeError("MCP registration is pending; resolve issuance before leaving")
        subjects = list((_index(selected).get("credentials") or {}).keys())
        subjects.sort(key=lambda item: item == "client-device")
        return [_revoke(subject, selected) for subject in subjects]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="oc credentials")
    parser.add_argument("subjects", nargs="*")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args(argv)
    result = revoke_all() if args.all else [revoke(subject) for subject in args.subjects]
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["revoke", "revoke_all"]
