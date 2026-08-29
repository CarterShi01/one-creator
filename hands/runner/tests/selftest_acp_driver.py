#!/usr/bin/env python3
"""Gate-1: every executor uses the same ACP driver and bridge."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hands.runner.oc_runner import gateway_client as gateway
from hands.runner.oc_runner import registry
from hands.runner.oc_runner.drivers.acp import AcpDriver


def main() -> int:
    drivers = registry.all_drivers()
    acp_drivers = {name: driver for name, driver in drivers.items() if name.endswith("-acp")}
    assert set(acp_drivers) == {"hermes-acp", "claude-code-acp", "codex-acp"}
    assert all(isinstance(driver, AcpDriver) for driver in acp_drivers.values())
    assert {driver.descriptor.protocol for driver in acp_drivers.values()} == {"acp"}
    assert {name for name in drivers if name.endswith("-omnigent")} == {
        "hermes-omnigent", "claude-code-omnigent", "codex-omnigent",
    }

    original_health = gateway.health
    original_start = gateway.start_run
    original_observe = gateway.observe_run
    try:
        gateway.health = lambda cfg: {"ok": True, "status": "healthy"}
        for name, driver in acp_drivers.items():
            cfg = {
                "drivers": {name: {"enabled": True, "transport": "acp", "gateway": {"url": "http://acp.test"}}},
                "gateway": {},
            }
            assert driver.health(cfg).ready

        with tempfile.TemporaryDirectory(prefix="oc-acp-driver-") as directory:
            cfg = {
                "engine": "hermes",
                "gateway": {"url": "http://acp.test", "observe_seconds": 0.001},
                "runlog": {"dir": directory},
            }
            gateway.start_run = lambda *_args, **_kwargs: {"run_id": "acp-run-1"}
            gateway.observe_run = lambda *_args, **_kwargs: {
                "status": "completed",
                "cursor": "1",
                "events": [{"seq": 1, "type": "run.completed", "payload": {"result": "done"}}],
            }
            result = drivers["hermes-acp"].run(
                {"id": "TASK-1", "board": "demo/wi", "run_id": "claim-1", "project": "demo", "workdir": directory},
                {"context": "contract"},
                cfg,
                None,
            )
            assert result["sig"] == "done" and result["gateway_run_id"] == "acp-run-1"
    finally:
        gateway.health = original_health
        gateway.start_run = original_start
        gateway.observe_run = original_observe

    print("0119 Gate-1 ACP driver: one implementation serves all executors")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
