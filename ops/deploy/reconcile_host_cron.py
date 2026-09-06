#!/usr/bin/env python3
"""Reconcile OC-owned host cron lines while preserving unrelated user entries."""
from __future__ import annotations

import argparse
import os
import shlex
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BEGIN = "# BEGIN ONE-CREATOR MANAGED"
END = "# END ONE-CREATOR MANAGED"
LEGACY_PATTERNS = (
    "learning_heartbeat.sh", "team/governance/usage/sweep.py",
    "team/team-ops/usage/sweep.py", "ops/observe/doctor.py",
    "notebook-backup.sh",
)


def _env_value(name: str, env_file: Path) -> str:
    path = env_file
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip()
    return ""


def managed_block(env_file: Path = ROOT / ".env") -> str:
    storage = _env_value("OC_STORAGE_ROOT", env_file)
    if not storage or not os.path.isabs(storage):
        raise RuntimeError(".env OC_STORAGE_ROOT must be an absolute path")
    notebook = _env_value("OC_NOTEBOOK_DIR", env_file)
    if not notebook or not os.path.isabs(notebook):
        raise RuntimeError(".env OC_NOTEBOOK_DIR must be an absolute path")
    repo = shlex.quote(os.fspath(ROOT))
    storage_env = "OC_STORAGE_ROOT=" + shlex.quote(storage)
    notebook_env = "OC_NOTEBOOK_DIR=" + shlex.quote(notebook)
    return "\n".join((
        BEGIN,
        "# Notebook owns Vault synchronization; Ops only schedules it on the core host.",
        f"*/15 * * * * {notebook_env} /bin/bash {repo}/oc_app/modules/notebook/operations/notebook-backup.sh >> /tmp/oc-notebook-backup.log 2>&1",
        "# Learning watchdog stays outside Hermes so scheduler failure remains observable.",
        f"30 9 * * * {storage_env} OC_HB_BACKUP_MAX_S=10800 /bin/bash {repo}/storage/storage-ops/learning_heartbeat.sh >> /tmp/learning-heartbeat.log 2>&1",
        "# Pull telemetry in OC App: it owns the usage ledger; Hermes is queried through Provider API.",
        "45 9 * * * docker exec oc-app python3 -m oc_app.hosts.workers.team_usage >> /tmp/oc-usage-sweep.log 2>&1",
        "# Slow-changing infrastructure health projection and daily alert.",
        f"0 * * * * {storage_env} python3 {repo}/ops/observe/doctor.py >> /tmp/oc-doctor-refresh.log 2>&1",
        "5 * * * * docker exec oc-app python3 -m oc_app.hosts.workers.founder_signal_conditions >> /tmp/oc-founder-conditions.log 2>&1",
        END,
    ))


def reconcile_text(current: str, env_file: Path = ROOT / ".env") -> str:
    kept = []
    inside = False
    for line in current.splitlines():
        if line.strip() == BEGIN:
            inside = True
            continue
        if line.strip() == END:
            inside = False
            continue
        if inside or any(pattern in line for pattern in LEGACY_PATTERNS):
            continue
        kept.append(line)
    while kept and not kept[-1].strip():
        kept.pop()
    return "\n".join((*kept, "", managed_block(env_file), ""))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    options = parser.parse_args(argv)
    if not options.env_file.is_file():
        raise RuntimeError(f"missing environment file: {options.env_file}")
    current = subprocess.run(["crontab", "-l"], text=True, capture_output=True).stdout
    desired = reconcile_text(current, options.env_file)
    if options.check:
        if current == desired:
            print("host cron: reconciled")
            return 0
        print("host cron: drift")
        return 1
    subprocess.run(["crontab", "-"], input=desired, text=True, check=True)
    print("host cron: updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
