#!/usr/bin/env python3
"""Internal `oc project inspect|apply --ticket` protocol used by Agent prompts."""

from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from distribution.client.connection import ConnectionRegistry, canonical_hand
from distribution.client.state import ClientLayout
from distribution.client.workspace_observation import observe_current_workspace

from .apply import ProjectBindingApplier
from .manifest import inspect_local_state


def _hand(layout: ClientLayout, target: str | None) -> str:
    # The ticket was issued for one target; use that Hand's credential rather
    # than guessing when several Agents are connected on this machine.
    connections = ConnectionRegistry(layout)
    return canonical_hand(target) if target else connections.default_hand()


def _request(url: str, token: str, *, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, method="GET" if body is None else "POST",
                                     headers={"Authorization": f"Bearer {token}",
                                              "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        path = urllib.parse.urlsplit(url).path
        if error.headers.get("x-oc-gateway") == "not-forwarded":
            raise RuntimeError(
                f"OC gateway does not forward {path}; the gateway is older than this Client "
                "and must be redeployed") from error
        try:
            detail = json.loads(error.read() or b"{}").get("error")
        except (ValueError, AttributeError):
            detail = None
        raise RuntimeError(f"OC App rejected {path} (HTTP {error.code}"
                           + (f": {detail}" if detail else "") + ")") from error


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="oc project")
    sub = parser.add_subparsers(dest="command", required=True)
    inspect = sub.add_parser("inspect")
    inspect.add_argument("--root", default=os.getcwd())
    apply = sub.add_parser("apply")
    apply.add_argument("--ticket", required=True)
    apply.add_argument("--root", default=os.getcwd())
    apply.add_argument("--target", default="",
                       help="the target_id the ticket was issued for")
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
    hand = _hand(layout, args.target or None)
    token = ConnectionRegistry(layout).token(hand)
    base = app_base.rstrip("/")
    envelope = _request(base + "/v1/project-binding?" + urllib.parse.urlencode({"ticket": args.ticket}), token)
    if envelope["manifest"]["target_id"] != hand:
        raise RuntimeError(f"binding ticket was issued for {envelope['manifest']['target_id']}, "
                           f"not {hand}; pass --target {envelope['manifest']['target_id']}")
    if envelope.get("state") == "applied":
        confirmed = envelope["receipt"]
    else:
        receipt = ProjectBindingApplier(layout).apply(envelope["manifest"], root=args.root)
        confirmed = _request(base + "/v1/project-binding/receipt", token,
                             body={"ticket": args.ticket, "receipt": receipt})
    # Applying a binding is the local completion boundary.  Registration and
    # first-route selection are part of it, not a second command the human has
    # to discover and run.  The receipt is already durable here, so a failed
    # registration is reported as such and retried with the same ticket.
    try:
        observation = observe_current_workspace(args.root, client_root=layout.root)
    except Exception as error:  # noqa: BLE001 - surfaced verbatim to the Agent
        print(json.dumps({
            "binding": confirmed,
            "workspace": {"registered": False, "error": str(error),
                          "retry": "rerun `oc project apply` with the same ticket"},
        }, ensure_ascii=False, sort_keys=True))
        return 3
    print(json.dumps({"binding": confirmed, "workspace": observation["observation"]},
                     ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
