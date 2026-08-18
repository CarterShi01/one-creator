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
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import identity                                                     # noqa: E402
import transport                                                    # noqa: E402

# An interactive seat re-beats no more often than this. Mirrors
# `activity/core/scan.yaml: presence.interactive_beat_min_interval_seconds`;
# the probe cannot read that file (it ships without the repository), so the
# value is carried in the installed config and this is the fallback.
DEFAULT_BEAT_INTERVAL = 60


def _stamp_path():
    return os.path.join(transport.home(), ".beat-stamp")


def _throttled(interval):
    """True when the last beat is recent enough that another says nothing new."""
    if interval <= 0:
        return False
    try:
        age = time.time() - os.path.getmtime(_stamp_path())
    except OSError:
        return False
    return age < interval


def _touch_stamp():
    path = _stamp_path()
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
    if _throttled(interval) and not args.force:
        return {"ok": True, "skipped": "throttled"}

    arguments = {
        "node_id": identity.node_id(session),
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

    outcome = transport.report("activity_beat", arguments)
    _touch_stamp()
    return outcome


def cmd_scan(args):
    """Report this machine's session inventory. Implemented in the scan phase."""
    del args
    return {"ok": False, "error": "scan-not-implemented"}


def cmd_status(args):
    del args
    pending = 0
    try:
        with open(transport.outbox_path(), encoding="utf-8") as stream:
            pending = len([line for line in stream if line.strip()])
    except OSError:
        pending = 0
    try:
        last_beat = int(time.time() - os.path.getmtime(_stamp_path()))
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
