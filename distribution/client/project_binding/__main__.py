#!/usr/bin/env python3
"""Internal `oc project inspect|apply --ticket` protocol used by Agent prompts."""

from __future__ import annotations

import argparse
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

from distribution.client.connection import ConnectionRegistry
from distribution.client.state import ClientLayout
from distribution.client.workspace_observation import observe_current_workspace

from .apply import ProjectBindingApplier
from .manifest import inspect_local_state


def _token(layout: ClientLayout) -> str:
    connections = ConnectionRegistry(layout)
    return connections.token(connections.default_hand())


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
        confirmed = envelope["receipt"]
    else:
        receipt = ProjectBindingApplier(layout).apply(envelope["manifest"], root=args.root)
        confirmed = _request(base + "/v1/project-binding/receipt", token,
                             body={"ticket": args.ticket, "receipt": receipt})
    # Applying a binding is the local completion boundary.  Registration and
    # first-route selection are part of it, not a second command the human has
    # to discover and run.
    observe_current_workspace(args.root, client_root=layout.root)
    print(json.dumps(confirmed, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
