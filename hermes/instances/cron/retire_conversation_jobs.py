#!/usr/bin/env python3
"""One-way cutover guard: Conversation keeps history but executes no schedules."""

from __future__ import annotations

import argparse
import json


def retire(*, check: bool = False) -> dict:
    from cron import jobs as cron_jobs

    enabled = [row for row in cron_jobs.load_jobs() if row.get("enabled", True)]
    if not check:
        for row in enabled:
            cron_jobs.pause_job(str(row["id"]), "execution moved to isolated Cron Hermes")
    return {"check": check, "enabled_found": [str(row.get("name") or row["id"]) for row in enabled],
            "paused": [] if check else [str(row.get("name") or row["id"]) for row in enabled]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args(argv)
    result = retire(check=options.check)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 1 if options.check and result["enabled_found"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
