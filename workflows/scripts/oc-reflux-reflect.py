#!/usr/bin/env python3
"""Thin no-agent cron trigger for the Brain-owned reflux Workflow producer."""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import sys

import workflow_trigger


def default_run_id(now=None):
    stamp = (now or dt.datetime.now(dt.timezone.utc)).isocalendar()
    return "oc-reflux-reflect-weekly:%04d-W%02d" % (stamp.year, stamp.week)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--brain")
    args = parser.parse_args(list(argv or sys.argv[1:]))
    run_id = args.run_id or default_run_id()
    try:
        result = asyncio.run(workflow_trigger.call_brain(
            "work_reflux_start", {"run_id": run_id}, args.brain))
        if not result.get("ok"):
            raise RuntimeError(str(result.get("error") or "reflux producer rejected"))
    except Exception as error:  # noqa: BLE001 -- cron needs a visible non-zero failure
        print("reflux trigger failed: %s: %s" % (type(error).__name__, error), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
