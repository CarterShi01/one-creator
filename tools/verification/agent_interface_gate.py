#!/usr/bin/env python3
"""Layered verification orchestrator for the Agent interface compiler."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def commands(mode: str, report: Path) -> list[tuple[str, list[str], int]]:
    py = sys.executable
    offline = [
        ("domain-layout", [py, "tools/verification/check_domain_layout.py"], 60),
        ("domain-surface-drift", [py, "domain/compiler/build_surfaces.py", "--check"], 180),
        ("domain-surface-contract", [py, "domain/tests/selftest_surface_v2.py"], 180),
        ("domain-kernel", [py, "domain/ops/selftest_domain_kernel.py"], 180),
        ("domain-context", [py, "domain/ops/selftest_context_protocol.py"], 180),
        ("team-contract", [py, "team/team-ops/validate.py"], 300),
        ("team-lifecycle", ["bash", "team/governance/tests/selftest_lifecycle.sh"], 300),
        ("agent-profile-drift", [py, "agent-profile/ops/compile.py", "--check"], 300),
        ("agent-profile-contract", [py, "agent-profile/ops/validate.py"], 300),
        ("brain-contract", ["bash", "brain-mcp/run-selftests.sh"], 1800),
        ("architecture-drift", [py, "architecture/views/gen_system_model.py", "--check"], 180),
        ("architecture-contract", [py, "architecture/architecture-ops/validate_model.py"], 180),
        ("semantic-cards", [py, "brain-mcp/app/semantic/compiler/validate.py"], 180),
        ("semantic-package-drift", [py, "brain-mcp/app/semantic/compiler/build.py", "--check"], 180),
        ("semantic-inventory-drift", [py, "brain-mcp/app/semantic/compiler/inventory.py", "--check"], 180),
        ("distribution-contract", [py, "distribution/tests/selftest_v2.py"], 600),
        ("distribution-squad", [py, "distribution/tests/selftest_squad_policy.py"], 180),
        ("runner-contract", [py, "runner/tests/selftest_release.py"], 300),
        ("module-dependencies", [py, "tools/verification/check_agent_interface_dependencies.py"], 180),
        ("e2e-catalog", ["bash", "e2e/run.sh", "audit"], 300),
    ]
    install = [("native-target-install", [py, "distribution/tests/selftest_native_install.py"], 1800)]
    live = [("live-agent-interface", [py, "tools/verification/check_live_agent_interface.py",
                                       "--base", os.environ.get("OC_BRAIN", "http://100.80.85.62:8932"),
                                       "--out", str(report / "live-interface.json")], 600)]
    hand = [("hand-smoke", ["bash", "e2e/run.sh", "live", "--only", "CC01,CC07,TM01"], 1200)]
    release = [
        ("e2e-dry", ["bash", "e2e/run.sh", "dry"], 3600),
        ("runner-zone0", ["bash", "e2e/run.sh", "runner", "zone0"], 1800),
    ]
    selected = list(offline)
    if mode in {"install", "live", "hand", "release"}:
        selected += install
    if mode in {"live", "hand", "release"}:
        selected += live
    if mode in {"hand", "release"}:
        selected += hand
    if mode == "release":
        selected += release
    return selected


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("offline", "install", "live", "hand", "release"))
    parser.add_argument("--report-dir")
    args = parser.parse_args()
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report = Path(args.report_dir or REPO / ".oc" / "verification" / f"{stamp}-{args.mode}")
    report.mkdir(parents=True, exist_ok=True)
    receipt = {"schema": "oc.agent-interface-gate/1", "mode": args.mode,
               "started_at": dt.datetime.now(dt.timezone.utc).isoformat(), "steps": []}
    receipt_path = report / "receipt.json"
    atomic_json(receipt_path, receipt)
    for label, command, timeout in commands(args.mode, report):
        print(f"\n== {label} ==", flush=True)
        started = dt.datetime.now(dt.timezone.utc)
        log_path = report / f"{len(receipt['steps']) + 1:02d}-{label}.log"
        with log_path.open("w", encoding="utf-8") as log:
            process = subprocess.Popen(["timeout", str(timeout), *command], cwd=REPO, text=True,
                                       stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, bufsize=1)
            assert process.stdout is not None
            for line in process.stdout:
                print(line, end="", flush=True)
                log.write(line)
            returncode = process.wait()
        finished = dt.datetime.now(dt.timezone.utc)
        step = {"name": label, "command": command, "status": "pass" if returncode == 0 else "fail",
                "returncode": returncode, "started_at": started.isoformat(),
                "finished_at": finished.isoformat(), "duration_seconds": (finished - started).total_seconds(),
                "log": log_path.name}
        receipt["steps"].append(step)
        atomic_json(receipt_path, receipt)
        if returncode:
            receipt["status"] = "fail"; receipt["finished_at"] = finished.isoformat()
            atomic_json(receipt_path, receipt)
            print(f"\n✗ gate failed at {label}; receipt={receipt_path}")
            return returncode
    receipt["status"] = "pass"
    receipt["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    atomic_json(receipt_path, receipt)
    print(f"\n✓ agent interface {args.mode} gate passed; receipt={receipt_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
