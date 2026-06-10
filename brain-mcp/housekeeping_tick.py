#!/usr/bin/env python3
"""Cron entry for idle housekeeping (ADR 0009 — the deterministic remnant of the retired
reconcile loop). One sweep: reclaim crashed/stale running cards + promote dependency-ready
todos. **Zero spawn, zero orchestration** (discovery routing / re-plan belongs to Hermes chat).

Only needed for the IDLE case (no Hermes/CC activity): normal completion already promotes via
complete_task; this catches crashed-worker reclaim + non-completion-path promotes.

Usage (crontab / systemd timer,例:每 5 分钟):
    */5 * * * *  OC_HERMES_SRC=/opt/hermes /opt/hermes/.venv/bin/python \\
                 /one-creator/brain-mcp/housekeeping_tick.py [board]
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import housekeeping as HK  # noqa: E402


def main():
    board = sys.argv[1] if len(sys.argv) > 1 else None
    print(json.dumps(HK.sweep(board=board), ensure_ascii=False))


if __name__ == "__main__":
    main()
