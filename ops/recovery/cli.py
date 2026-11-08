#!/usr/bin/env python3
"""Trusted owner recovery; explicit private file/pinned SSH, no automatic stop/resume."""
import argparse
import json
from pathlib import Path
import signal
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ops.recovery.orchestrator import execute, load_config, plan, status
from ops.recovery.process import interrupted


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('plan', 'run', 'status', 'verify', 'restore'))
    parser.add_argument('--config', type=Path, help='explicit private JSON; no env/default home discovery')
    parser.add_argument('--job', action='append', default=[], help='select existing environment owner job ID')
    parser.add_argument('--run-id', help='trusted retained receipt ID, NOT a system checkpoint')
    parser.add_argument('--target', help='restore: new isolated absolute target; parent must be private')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--source-stopped', action='store_true')
    parser.add_argument('--approved-window', action='store_true', help='operator approved maintenance window')
    parser.add_argument('--approve-compatibility', help='restore only: exact old/current identity challenge SHA256')
    parser.add_argument('--verification-level', default='remote-payload',
                        choices=('remote-payload', 'decrypted-owner-verify'))
    args = parser.parse_args(argv)
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        if args.action in ('plan', 'status', 'verify') and (args.apply or args.source_stopped or args.approved_window or args.target):
            raise ValueError('mutation flags on read/verify action')
        config = load_config(args.config)
        if args.action == 'plan':
            report = plan(config, args.job)
        elif args.action == 'status':
            report = status(config, args.run_id)
        else:
            report = execute(config, args.job, action=args.action, run_id=args.run_id,
                             target=args.target, apply=args.apply, source_stopped=args.source_stopped,
                             approved_window=args.approved_window, approve_compatibility=args.approve_compatibility,
                             verification_level=args.verification_level)
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
        return int(not report['ok'])
    except (Exception, KeyboardInterrupt):
        # No exception text / traceback / subprocess stderr / credential values.
        print(json.dumps({'ok': False, 'status': 'failed', 'reason': 'recovery-rejected',
                          'production_gate': 'blocked'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
