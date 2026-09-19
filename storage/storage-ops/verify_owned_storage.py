#!/usr/bin/env python3
"""Single local acceptance entry; flat serial suites, live logs, source lock.

Default full tier requires explicit preinstalled Python 3.12 and 3.11 paths.
No downloads, production CLI actions, external network or ambient credentials.
HTTP and GPG/Git fixtures are local only. SSH uses an explicit isolated dependency
path and a loopback-only network namespace. Results/logs remain outside checkout.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

from verify_oc_sql_batch import BUSINESS_CHECKS
from verify_oc_files_batch import CHECKS as FILE_CHECKS, CONTENT_CHECKS

REPO = Path(__file__).resolve().parents[2]
SOURCE_ROOTS = ("storage", "oc_app", "automation", "hands/control", "hands/task_sessions",
                "ops", "distribution", "tools/verification", "goal", "project", "workitem",
                "substrate", "brain-mcp", "capability", "context", "runner", "hermes/api")
SOURCE_SUFFIXES = {".py", ".json", ".yaml", ".yml", ".toml", ".sh", ".ps1", ".md"}
PRUNE = {"providers", "vendor", "upstream", "__pycache__", "node_modules", "oc-storage"}
TEAM_CHECKS = (
    "check_team_drafts", "check_team_ops", "check_team_acquisition", "check_team_learning",
    "check_team_domain", "check_team_assignment", "check_team_selectors", "check_operational_hosts",
    "check_hermes_provider_boundary", "check_resident_hermes_topology",
)
ACCOUNT_CHECKS = (
    "check_account_domain_policies", "check_account_permissions", "check_account_credentials",
    "check_account_device_authorizations", "check_account_domain", "check_account_recovery", "check_schedule_domain",
    "check_schedule_transport", "check_account_http_session", "check_single_facade_host",
)


def snapshot(root=REPO):
    """Hash code, tests, owner declarations, recipes and metadata, incl. untracked.

    Never hash .env, DBs, private state, provider source or user's .claude/team.
    Documentation evidence is intentionally outside this *source* digest.
    Metadata catches edit-and-revert as well as persistent content changes.
    """
    paths = [root / name for name in ("pyproject.toml", "hermes/__init__.py",
             "hermes/provider_contract.py", "hermes/provider_service.py")]
    for name in SOURCE_ROOTS:
        if not (root / name).exists():
            continue
        for directory, dirs, files in os.walk(root / name):
            dirs[:] = sorted(d for d in dirs if (d not in PRUNE or
                             (Path(directory) == root / "storage" and d == "providers"))
                             and not d.startswith("."))
            paths.extend(Path(directory) / f for f in sorted(files)
                         if not f.startswith(".") and (Path(f).suffix in SOURCE_SUFFIXES or f == "Dockerfile"))
    result = {}
    for path in sorted(set(paths)):
        if not path.exists():
            continue
        if path.is_symlink():
            raise ValueError("source symlink requires explicit review: " + str(path))
        before = path.stat()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        after = path.stat()
        if (before.st_mtime_ns, before.st_ctime_ns, before.st_size) != (after.st_mtime_ns, after.st_ctime_ns, after.st_size):
            raise ValueError("source changed while hashing: " + str(path))
        result[path.relative_to(root).as_posix()] = [digest, after.st_mtime_ns, after.st_ctime_ns, after.st_size]
    return result


def source_digest(state):
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


def cases(tier="full"):
    """Deduplicate by argv, retaining all membership labels and dynamic tests."""
    result = {}

    def add(group, *args):
        result.setdefault(tuple(args), []).append(group)

    add("boundary", "storage/storage-ops/check_owned_boundary.py")
    add("boundary", "storage/storage-ops/selftest_owned_boundary.py")
    add("harness", "storage/storage-ops/selftest_owned_verification.py")
    add("layout", "storage/storage-ops/validate_layout.py")
    add("layout-red", "storage/storage-ops/validate_layout.py", "--selftest")
    if tier == "quick":
        return result
    for path in sorted((REPO / "storage/storage-ops").glob("selftest_*.py")):
        add("SQL/storage", path.relative_to(REPO).as_posix())
    for name in BUSINESS_CHECKS:
        add("SQL/storage", "-m", "oc_app.tests." + name)
    add("SQL/storage", "-m", "distribution.tests.selftest_project_binding")
    for name in FILE_CHECKS:
        add("file-business", "-m", "oc_app.tests." + name)
    for name in CONTENT_CHECKS:
        add("OpenViking/content", "-m", name)
    for name in TEAM_CHECKS:
        add("TeamUsage", "-m", "oc_app.tests." + name)
    for filename in ("selftest_team_usage.py", "selftest_suggestion_writers.py"):
        add("TeamUsage", "storage/storage-ops/" + filename)
    for name in ("usage", "gateway_usage", "hermes_usage", "otel_usage", "usage_sweep"):
        add("TeamUsage", "-m", "oc_app.modules.team.adapters." + name, "--selftest")
    for name in ACCOUNT_CHECKS:
        add("Account/HTTP", "-m", "oc_app.tests." + name)
    for name in ("check_runtime_center", "check_task_automation"):
        add("upstream-integration", "-m", "oc_app.tests." + name)
    for name in ("selftest_recovery", "selftest_final_recovery_review", "selftest_openviking_recovery_dispatch", "selftest_host_cron",
                 "selftest_deploy_plan", "selftest_startup_catalog"):
        add("Ops", "ops/tests/" + name + ".py")
    add("Ops/SSH loopback", "ops/tests/ssh_loopback.py")
    # General file/SQL/recovery suites remain dynamically included above.
    return result


NETWORK_GUARD = '''import sys
def guard(event, args):
    if event in ("socket.connect", "socket.bind"):
        address = args[1]
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1", "localhost"):
            raise PermissionError("acceptance forbids non-loopback network")
    if event == "socket.getaddrinfo" and args[0] not in (None, "localhost", "127.0.0.1", "::1"):
        raise PermissionError("acceptance forbids external DNS")
sys.addaudithook(guard)
'''


def isolated_environment(directory, guard):
    home = directory / "home"
    home.mkdir()
    env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "USER", "LOGNAME") if k in os.environ}
    env.update(HOME=str(home), XDG_CONFIG_HOME=str(home / "config"), XDG_CACHE_HOME=str(home / "cache"),
               GNUPGHOME=str(home / "gnupg"), TMPDIR=str(directory),
               OC_STORAGE_ROOT=str(directory / "storage"), OC_PLATFORM_ROOT=str(directory / "platform"),
               OC_NOTEBOOK_DIR=str(directory / "vault"), PYTHONPATH=str(guard) + os.pathsep + str(REPO),
               PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1", PYTHONUTF8="1",
               PREFECT_SERVER_ANALYTICS_ENABLED="false", OC_TEST_STARTUP_TIMEOUT="90",
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null", GIT_TERMINAL_PROMPT="0",
               GIT_ALLOW_PROTOCOL="file", GIT_PAGER="cat")
    return env


def run_case(command, env, log, cwd=REPO):
    """Stream each line immediately; wait/reap group, no sleep or polling loop."""
    with log.open("x", encoding="utf-8") as output:
        child = subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
        try:
            assert child.stdout is not None
            for line in child.stdout:
                print(line, end="", flush=True)
                output.write(line)
                output.flush()
            return child.wait()
        finally:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()
            if child.stdout:
                child.stdout.close()
            # Linux subreaper adopts any same-group orphan left by a test.
            while True:
                try:
                    os.waitpid(-child.pid, 0)
                except ChildProcessError:
                    break


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tier", choices=("quick", "full"), default="full")
    parser.add_argument("--python312", type=Path, help="preinstalled isolated CPython 3.12")
    parser.add_argument("--python311", type=Path, help="preinstalled isolated CPython 3.11 (must reject SQL)")
    parser.add_argument("--compat-deps", type=Path, help="isolated PyYAML deps for SQL-only probes; never used by main suites")
    parser.add_argument("--ssh-test-deps", type=Path, help="preinstalled isolated AsyncSSH 2.22.0; used ONLY by loopback SSH test")
    parser.add_argument("--list", action="store_true", help="list flattened suites without executing")
    args = parser.parse_args(argv)
    suite = cases(args.tier)
    if args.list:
        print(json.dumps([{"argv": k, "groups": v} for k, v in suite.items()], indent=2))
        return 0
    if sys.platform != "linux" or sys.version_info < (3, 12):
        parser.error("Use Linux/WSL Python >=3.12 with SQLite setconfig support")
    if args.tier == "full" and not all((args.python312, args.python311, args.compat_deps, args.ssh_test_deps)):
        parser.error("full tier requires --python312 --python311 --compat-deps --ssh-test-deps; no implicit downloads/skips")
    if ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) != 0:
        raise RuntimeError("Linux subreaper unavailable")
    logs = Path(tempfile.mkdtemp(prefix="oc-owned-acceptance-", dir="/tmp"))
    guard = logs / "guard"
    guard.mkdir()
    (guard / "sitecustomize.py").write_text(NETWORK_GUARD)
    before = snapshot()
    (logs / "source-start.json").write_text(json.dumps(before, sort_keys=True))
    started = time.time()
    records = []
    print("ACCEPTANCE_LOGS " + str(logs), flush=True)
    print("SOURCE_START " + source_digest(before), flush=True)
    commands = [(list(argv), groups, sys.executable, None) for argv, groups in suite.items()]
    if args.tier == "full":
        for version, executable in (("3.12", args.python312), ("3.11", args.python311)):
            commands.append((["storage/storage-ops/probe_python_sql.py", "--expect", version],
                             ["Python compatibility"], str(executable), str(args.compat_deps)))
    failure = None
    try:
        for index, (arguments, groups, python, deps) in enumerate(commands, 1):
            with tempfile.TemporaryDirectory(prefix="oc-owned-case-", dir="/tmp") as tmp:
                env = isolated_environment(Path(tmp), guard)
                if deps:
                    env["PYTHONPATH"] += os.pathsep + deps
                command = [python, "-B", "-u", *arguments]
                if arguments == ['ops/tests/ssh_loopback.py']:
                    # No ambient switch enables network. The sole SSH entry is
                    # kernel-isolated (also constrains native Git/OpenSSH), not
                    # merely protected by the Python audit hook.
                    env['PYTHONPATH'] += os.pathsep + str(args.ssh_test_deps.resolve(strict=True))
                    command = ['/usr/bin/unshare', '--user', '--map-root-user', '--net', *command]
                print(f"=== {index}/{len(commands)} {groups}: {' '.join(command)} ===", flush=True)
                code = run_case(command, env, logs / f"{index:03d}.log")
                records.append(dict(argv=command, groups=groups, exit=code))
                print(f"=== EXIT {code} ===", flush=True)
                if code:
                    failure = "child-failed"
                    break
    except BaseException as exc:
        failure = type(exc).__name__
        raise
    finally:
        after = snapshot()
        changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
        summary = dict(status="invalid" if changed else ("failed" if failure else "passed"),
                       tier=args.tier, planned=len(commands), completed=len(records),
                       passed=sum(r["exit"] == 0 for r in records), source_start=source_digest(before),
                       source_end=source_digest(after), changed=changed, failure=failure,
                       elapsed_seconds=round(time.time() - started, 3), records=records,
                       production="blocked-not-run", network="loopback-python/local-file-git; SSH-only-explicit-loopback-netns")
        (logs / "source-end.json").write_text(json.dumps(after, sort_keys=True))
        (logs / "summary.json").write_text(json.dumps(summary, indent=2))
        print(json.dumps({k: v for k, v in summary.items() if k != "records"}, indent=2), flush=True)
        print("ACCEPTANCE_LOGS " + str(logs), flush=True)
    return int(summary["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
