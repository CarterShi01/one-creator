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
    "ops/recovery/cli.py",
)


def _env_value(name: str, env_file: Path) -> str:
    path = env_file
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip()
    return ""


def recovery_verify_line(config=None, run_id=None, job=None) -> str:
    """Optional verification only. Never fabricate recurring stop/apply approval."""
    if config is None:
        if run_id or job:
            raise ValueError('recovery config required')
        return ''
    # Lazy import keeps existing standalone deploy entry and cold generator intact.
    import sys
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from ops.recovery.orchestrator import load_config, plan, status
    settings = load_config(Path(config))
    selection = plan(settings, [job])
    receipt = status(settings, run_id)
    if not selection['ok'] or not any(r.get('job_id') == job and r.get('published')
                                      for r in receipt['jobs']):
        raise ValueError('published recovery evidence required before scheduling')
    argv = [str(ROOT / '.venv/bin/python'), '-B', str(ROOT / 'ops/recovery/cli.py'),
            'verify', '--config', str(config), '--run-id', run_id, '--job', job]
    if any('\n' in x or '\r' in x or '%' in x for x in argv):
        raise ValueError('unsafe cron arguments')
    return '15 4 * * * ' + shlex.join(argv) + ' > /dev/null 2>&1'


def managed_block(env_file: Path = ROOT / ".env", *, recovery=None) -> str:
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
        "# Learning watchdog stays outside external schedulers so their failure remains observable.",
        f"30 9 * * * {storage_env} OC_HB_BACKUP_MAX_S=10800 /bin/bash {repo}/storage/storage-ops/learning_heartbeat.sh >> /tmp/learning-heartbeat.log 2>&1",
        "# Pull telemetry in OC App: it owns the usage ledger; external Agent observations use public APIs.",
        "45 9 * * * docker exec oc-app python3 -m oc_app.hosts.workers.team_usage >> /tmp/oc-usage-sweep.log 2>&1",
        "# Slow-changing infrastructure health projection and daily alert.",
        f"0 * * * * {storage_env} python3 {repo}/ops/observe/doctor.py >> /tmp/oc-doctor-refresh.log 2>&1",
        "5 * * * * docker exec oc-app python3 -m oc_app.hosts.workers.message_conditions >> /tmp/oc-message-conditions.log 2>&1",
        *([recovery] if recovery else []),
        END,
    ))


def reconcile_text(current: str, env_file: Path = ROOT / ".env", *, recovery=None) -> str:
    if recovery and any(p in current for p in ('backup_oc_owned.py', 'omnigent-backup.sh')):
        raise ValueError('overlapping legacy backup cron needs manual review/removal')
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
    return "\n".join((*kept, "", managed_block(env_file, recovery=recovery), ""))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--recovery-config", type=Path)
    parser.add_argument("--recovery-run-id")
    parser.add_argument("--recovery-job")
    options = parser.parse_args(argv)
    if not options.env_file.is_file():
        raise RuntimeError(f"missing environment file: {options.env_file}")
    current = subprocess.run(["crontab", "-l"], text=True, capture_output=True).stdout
    recovery = recovery_verify_line(options.recovery_config, options.recovery_run_id,
                                    options.recovery_job)
    desired = reconcile_text(current, options.env_file, recovery=recovery)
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
