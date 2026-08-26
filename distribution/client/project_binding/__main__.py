#!/usr/bin/env python3
"""Internal `oc project inspect|apply --ticket` protocol used by Agent prompts."""

from __future__ import annotations

import argparse
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

from distribution.client.state import ClientLayout

from .apply import ProjectBindingApplier
from .manifest import inspect_local_state


def _token(layout: ClientLayout) -> str:
    supplied = os.environ.get("OC_TOKEN", "").strip()
    if supplied:
        return supplied
    path = layout.root / "credentials" / "access-token"
    try:
        if path.stat().st_mode & 0o077:
            raise PermissionError("OC Client credential permissions must be 0600")
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as error:
        raise RuntimeError("OC Client is not logged in; run /oc repair in the Agent") from error


def _request(url: str, token: str, *, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, method="GET" if body is None else "POST",
                                     headers={"Authorization": f"Bearer {token}",
                                              "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="oc project")
    sub = parser.add_subparsers(dest="command", required=True)
    inspect = sub.add_parser("inspect")
    inspect.add_argument("--root", default=os.getcwd())
    apply = sub.add_parser("apply")
    apply.add_argument("--ticket", required=True)
    apply.add_argument("--root", default=os.getcwd())
    apply.add_argument("--app-base", default=os.environ.get("OC_APP_BASE_URL", ""))
    args = parser.parse_args(argv)
    if args.command == "inspect":
        layout = ClientLayout.resolve().ensure()
        value = inspect_local_state(args.root)
        try:
            value["machine_ref"] = (layout.root / "machine-ref").read_text(encoding="utf-8").strip()
            value["target_ids"] = json.loads((layout.root / "targets.json").read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise RuntimeError("OC Client identity is incomplete; run /oc repair in the Agent") from error
        print(json.dumps(value, ensure_ascii=False, sort_keys=True))
        return 0
    layout = ClientLayout.resolve().ensure()
    app_base = args.app_base
    if not app_base:
        try:
            app_base = (layout.root / "app-base-url").read_text(encoding="utf-8").strip()
        except FileNotFoundError as error:
            raise RuntimeError("OC App endpoint is missing; run /oc repair in the Agent") from error
    token = _token(layout)
    base = app_base.rstrip("/")
    envelope = _request(base + "/v1/project-binding?" + urllib.parse.urlencode({"ticket": args.ticket}), token)
    if envelope.get("state") == "applied":
        print(json.dumps(envelope["receipt"], ensure_ascii=False, sort_keys=True))
        return 0
    receipt = ProjectBindingApplier(layout).apply(envelope["manifest"], root=args.root)
    confirmed = _request(base + "/v1/project-binding/receipt", token,
                         body={"ticket": args.ticket, "receipt": receipt})
    print(json.dumps(confirmed, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
