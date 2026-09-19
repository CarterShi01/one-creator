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
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        'OV relocation, two steps: python -m ops.recovery.cli restore --config CONFIG '
        '--job openviking-content --run-id ORIGINAL_RUN --target NEW_LOCAL_ROOT '
        '--apply --approved-window --restore-destination PRIVATE_JSON. '
        'Inspect required_destination_approval_sha256 in the failed receipt; '
        'repeat the same command with --approve-destination SHA256. '
        'Keep ORIGINAL_RUN and the original sources/config unchanged; '
        'the challenge step does not retrieve remote payloads or open API keys. '
        'PRIVATE_JSON uses schema oc.openviking-restore-destination/1 with '
        'endpoint, root_uri and api_key_file; keep it private (0600).'))
    parser.add_argument('action', choices=('plan', 'run', 'status', 'verify', 'restore'))
    parser.add_argument('--config', type=Path, help='explicit private JSON; no env/default home discovery')
    parser.add_argument('--job', action='append', default=[], help='select existing environment owner job ID')
    parser.add_argument('--run-id', help='trusted retained receipt ID, NOT a system checkpoint')
    parser.add_argument('--target', help='restore: new isolated absolute target; parent must be private')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--source-stopped', action='store_true')
    parser.add_argument('--approved-window', action='store_true', help='operator approved maintenance window')
    parser.add_argument('--approve-compatibility', help='restore only: exact old/current identity challenge SHA256')
    parser.add_argument('--restore-destination', type=Path,
                        help='approved OV restore only: private destination JSON, not a sources replacement')
    parser.add_argument('--approve-destination',
                        help='restore only: exact required_destination_approval_sha256 from step one')
    parser.add_argument('--verification-level', default='remote-payload',
                        choices=('remote-payload', 'decrypted-owner-verify'))
    args = parser.parse_args(argv)
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        if args.action in ('plan', 'status', 'verify') and (args.apply or args.source_stopped or args.approved_window or args.target):
            raise ValueError('mutation flags on read/verify action')
        destination_options = {}
        if args.restore_destination is not None or args.approve_destination is not None:
            if (args.action != 'restore' or not args.apply or not args.approved_window
                    or args.restore_destination is None or args.job != ['openviking-content']):
                raise ValueError('destination requires one approved OpenViking restore')
            destination_options = {'restore_destination': args.restore_destination,
                                   'approve_destination': args.approve_destination}
        config = load_config(args.config)
        if args.action == 'plan':
            report = plan(config, args.job)
        elif args.action == 'status':
            report = status(config, args.run_id)
        else:
            report = execute(config, args.job, action=args.action, run_id=args.run_id,
                             target=args.target, apply=args.apply, source_stopped=args.source_stopped,
                             approved_window=args.approved_window, approve_compatibility=args.approve_compatibility,
                             verification_level=args.verification_level, **destination_options)
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
        return int(not report['ok'])
    except (Exception, KeyboardInterrupt):
        # No exception text / traceback / subprocess stderr / credential values.
        print(json.dumps({'ok': False, 'status': 'failed', 'reason': 'recovery-rejected',
                          'production_gate': 'blocked'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())