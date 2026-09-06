#!/usr/bin/env python3
"""Bind source-controlled Cron jobs into OC's Schedule visibility table."""

from __future__ import annotations

import json
from pathlib import Path

from hermes.api import schedule_client
from oc_app.modules.schedule.adapters import ownership


MANIFEST = (Path(__file__).resolve().parents[4]
            / "hermes/instances/cron/system_jobs/jobs.json")
SYSTEM_OWNER = "system:cron"


def adopt() -> dict:
    desired = json.loads(MANIFEST.read_text(encoding="utf-8"))
    names = {str(row["name"]) for row in desired.get("jobs") or []}
    claimed, unchanged = [], []
    for job in schedule_client.list_jobs():
        if str(job.get("name") or "") not in names:
            continue
        job_id = str(job["id"])
        if ownership.owner_of(job_id) is None:
            ownership.claim(job_id, SYSTEM_OWNER)
            claimed.append(job_id)
        else:
            unchanged.append(job_id)
    return {"claimed": claimed, "unchanged": unchanged, "system_owner": SYSTEM_OWNER}


if __name__ == "__main__":
    print(json.dumps(adopt(), ensure_ascii=False, sort_keys=True))
