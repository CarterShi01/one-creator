#!/usr/bin/env python3
"""Contract checks for Runner-owned interactive Gateway relay."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner.oc_runner import agent_relay as relay
from runner.oc_runner import gateway_client as gateway


def check(label, value):
    print(("✓ " if value else "✗ ") + label)
    return bool(value)


def main() -> int:
    good = []
    relay._JOURNALS.clear()
    original_start = gateway.start_run
    original_approval = gateway.respond_approval
    try:
        gateway.start_run = lambda message, **kw: {"run_id": "run_1", "status": "started", "session_id": kw.get("session_id")}
        relay._ensure_pump = lambda *_args, **_kwargs: None
        run = relay.start("inspect", session_id="s_1", metadata={"principal": "founder"})
        good.append(check("starts via Runner gateway adapter", run["run_id"] == "run_1" and run["status"] == "running"))
        relay._append("run_1", {"event": "approval.request", "payload": {}})
        observed = relay.observe("run_1", "0")
        event = observed["events"][0]
        good.append(check("owns replay cursor and stable approval handle", observed["cursor"] == "1" and event["payload"]["approval_id"] == "approval_1"))
        calls = []
        gateway.respond_approval = lambda *args, **_kw: calls.append(args) or {"ok": True}
        relay.approve("run_1", "approval_1", "once")
        good.append(check("fences approval with relay-generated handle", calls == [("run_1", "approval_1", "once")]))
        rejected = False
        try: relay.approve("run_1", "approval_1", "once")
        except gateway.GatewayInvalid: rejected = True
        good.append(check("rejects replayed approval", rejected))
        good.append(check("contains no Brain import", "brain" not in relay.__file__.lower()))
    finally:
        gateway.start_run = original_start
        gateway.respond_approval = original_approval
    print(f"runner agent relay: {sum(good)}/{len(good)}")
    return 0 if all(good) else 1


if __name__ == "__main__": raise SystemExit(main())
