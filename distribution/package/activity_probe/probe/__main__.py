#!/usr/bin/env python3
"""The probe's command line: `beat`, `scan`, `status`.

Invoked three ways, and all three constrain what it may do:

  · from a session hook, where anything printed lands in an agent's context and
    a non-zero exit can abort a person's session
  · from cron, where nobody is watching the output
  · by hand as `oc activity status`, the one case that may print

So: no output except from `status` (and `--verbose`), and exit code 0 unless the
caller asked for a diagnosis. A probe that can break the work it observes is
worse than no probe.
"""

import argparse
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import identity                                                     # noqa: E402
import transport                                                    # noqa: E402
from distribution.client import session_inventory                   # noqa: E402

# An interactive seat re-beats no more often than this. Mirrors
# `activity/core/scan.yaml: presence.interactive_beat_min_interval_seconds`;
# the probe cannot read that file (it ships without the repository), so the
# value is carried in the installed config and this is the fallback.
DEFAULT_BEAT_INTERVAL = 60

# Where sessions live when installation did not say otherwise. Mirrors
# `activity/core/scan.yaml: scan.roots`; a root that does not exist is skipped in
# silence, which is how a machine with only one engine behaves correctly with no
# extra configuration.
DEFAULT_SCAN_ROOTS = {
    "claude-code": ["~/.claude/projects"],
    "codex": ["~/.codex/sessions"],
}


def _stamp_path(node_id=""):
    suffix = hashlib.sha256(str(node_id).encode()).hexdigest()[:16] if node_id else "legacy"
    return os.path.join(transport.home(), ".beat-stamps", suffix)


def _throttled(interval, node_id=""):
    """True when the last beat is recent enough that another says nothing new."""
    if interval <= 0:
        return False
    try:
        age = time.time() - os.path.getmtime(_stamp_path(node_id))
    except OSError:
        return False
    return age < interval


def _touch_stamp(node_id=""):
    path = _stamp_path(node_id)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(str(int(time.time())))
    except OSError:
        pass


def _hook_payload():
    """Read the hook's JSON from stdin, when there is one.

    Never blocks on a terminal: a hook is always piped, so a tty means a person
    ran this by hand and there is nothing to read.
    """
    if sys.stdin is None or sys.stdin.isatty():
        return {}
    try:
        raw = sys.stdin.read()
    except Exception:                       # noqa: BLE001
        return {}
    try:
        return json.loads(raw) if raw.strip() else {}
    except ValueError:
        return {}


def cmd_beat(args):
    payload = _hook_payload() if args.from_hook else {}
    session = args.session or payload.get("session_id") or ""
    cwd = args.cwd or payload.get("cwd") or os.getcwd()

    interval = int(args.interval if args.interval is not None
                   else identity.config().get("beat_interval_seconds",
                                              DEFAULT_BEAT_INTERVAL))
    node_id = identity.node_id(session)
    if _throttled(interval, node_id) and not args.force:
        return {"ok": True, "skipped": "throttled"}

    arguments = {
        "node_id": node_id,
        "kind": "interactive",
        "executor": identity.engine(),
        # An interactive seat reports zero capacity, which is what makes it
        # structurally unable to win an unattended card. The domain enforces it
        # too; sending anything else here would simply be rejected.
        "capacity": 0,
        "active": 0,
        "health": "ok",
    }
    project = identity.project(cwd)
    if project:
        arguments["project"] = project
    if identity.machine_ref():
        arguments["machine_ref"] = identity.machine_ref()
    if identity.hand_ref():
        arguments["hand_ref"] = identity.hand_ref()

    outcome = transport.report("activity/activity-beat", arguments)
    _touch_stamp(node_id)
    return outcome


def cmd_scan(args):
    """Report this machine's whole session inventory.

    Wholesale, not incremental: the machine is the only authority on what its own
    disk holds, so a full report is idempotent and self-healing — a deleted
    session file simply stops being reported. An incremental one would leave
    deleted sessions in the record forever and turn "recent activity" into
    "activity that ever happened".

    Retention and candidate thresholds are **not applied here**. They are policy a
    person tunes, they live on the server side, and a machine carrying its own
    copy would keep answering with last quarter's numbers.
    """
    config = identity.config()
    roots = config.get("scan_roots") or DEFAULT_SCAN_ROOTS
    rows, stats = session_inventory.collect(
        roots,
        max_files=int(config.get("max_files_per_scan") or 2000),
        deadline_seconds=int(config.get("max_seconds_per_scan") or 30))

    sightings = []
    for row in rows:
        cwd = row.get("cwd") or ""
        repo_root = _repo_root(cwd)
        project = identity.project(cwd)
        entry = {
            "session_id": row["session_id"], "engine": row["engine"], "cwd": cwd,
            "repo_root": repo_root, "first_at": row["first_at"],
            "last_at": row["last_at"], "turns": int(row.get("turns") or 0),
            "size_bytes": int(row.get("size_bytes") or 0),
        }
        if row.get("git_branch"):
            entry["git_branch"] = row["git_branch"]
        if project:
            # An anchored session contributes evidence, never text: the one
            # argument for keeping a line of body is that a *candidate* is
            # undecidable without it, and that does not apply here.
            entry["project"] = project
        sightings.append(entry)

    if args.dry_run:
        return {"ok": True, "dry_run": True, "machine": identity.machine(),
                "sightings": len(sightings), "stats": stats,
                "candidates_preview": sorted(
                    {row["repo_root"] for row in sightings if "project" not in row})[:20]}

    arguments = {"machine": identity.machine(), "sightings": sightings}
    if identity.machine_ref():
        arguments["machine_ref"] = identity.machine_ref()
    outcome = transport.report("activity/activity-scan", arguments)
    return {**outcome, "sightings": len(sightings), "stats": stats}


def _repo_root(cwd):
    """The git top level containing `cwd`, or `cwd` itself when there is none.

    Walked in Python rather than shelled out to git: a scan touches hundreds of
    directories, and this must not fork a process per session. A bare directory
    is a legitimate answer — plenty of real work happens outside a repository.
    """
    path = os.path.abspath(os.path.expanduser(str(cwd or "")))
    while True:
        if os.path.exists(os.path.join(path, ".git")):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            return os.path.abspath(os.path.expanduser(str(cwd or ""))) or path
        path = parent


def cmd_status(args):
    del args
    pending = 0
    try:
        with open(transport.outbox_path(), encoding="utf-8") as stream:
            pending = len([line for line in stream if line.strip()])
    except OSError:
        pending = 0
    try:
        stamp_root = os.path.join(transport.home(), ".beat-stamps")
        stamps = [os.path.getmtime(os.path.join(stamp_root, name))
                  for name in os.listdir(stamp_root)]
        last_beat = int(time.time() - max(stamps)) if stamps else None
    except OSError:
        last_beat = None
    return {
        "ok": True,
        "machine": identity.machine(),
        "machine_ref": identity.machine_ref() or "(undeclared)",
        "engine": identity.engine(),
        "node_id": identity.node_id(),
        "project_here": identity.project() or "(no anchor)",
        "brain": transport.endpoint() or "(not configured)",
        "token": "set" if transport.token() else "missing",
        "buffered_reports": pending,
        "seconds_since_last_beat": last_beat,
    }


def main(argv=None):
    # `--verbose` is declared on a shared parent so it works on either side of the
    # subcommand. A person typing `beat --verbose` and getting a usage error would
    # reasonably conclude the probe is broken.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--verbose", action="store_true",
                        help="print the outcome (hooks never pass this)")

    parser = argparse.ArgumentParser(prog="oc-activity", description=__doc__,
                                     parents=[common])
    sub = parser.add_subparsers(dest="command")

    beat = sub.add_parser("beat", parents=[common],
                          help="report that this seat is alive")
    beat.add_argument("--session", default="")
    beat.add_argument("--cwd", default="")
    beat.add_argument("--interval", type=int, default=None)
    beat.add_argument("--force", action="store_true",
                      help="beat even if the last one was recent")
    beat.add_argument("--from-hook", action="store_true",
                      help="read session_id/cwd from the hook JSON on stdin")
    beat.set_defaults(handler=cmd_beat)

    scan = sub.add_parser("scan", parents=[common],
                          help="report this machine's session inventory")
    scan.add_argument("--dry-run", action="store_true")
    scan.set_defaults(handler=cmd_scan)

    status = sub.add_parser("status", parents=[common],
                            help="what this probe knows about itself")
    status.set_defaults(handler=cmd_status)

    args = parser.parse_args(argv)
    if not getattr(args, "handler", None):
        parser.print_help()
        return 0

    try:
        outcome = args.handler(args)
    except Exception as error:              # noqa: BLE001 -- see the module docstring
        outcome = {"ok": False, "error": "%s: %s" % (type(error).__name__, error)}

    if args.command == "status" or args.verbose:
        print(json.dumps(outcome, ensure_ascii=False, indent=2, sort_keys=True))
    # Always zero. The one caller that wants a verdict (`status`) reads the JSON.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
