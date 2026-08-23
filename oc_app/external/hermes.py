"""Narrow public-port adapter for Hermes provider cron facilities.

Hermes owns physical schedules, persistence and delivery.  OC Schedule owns
the business-facing job semantics, authorization and Contexture tools.  No
Hermes Kanban or application-state authority crosses this boundary.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_source = os.environ.get("OC_HERMES_SRC", "")
_vendor = Path(__file__).resolve().parents[2] / "vendor" / "hermes-agent"
for candidate in (_source, str(_vendor)):
    if candidate and os.path.isdir(candidate) and candidate not in sys.path:
        sys.path.insert(0, candidate)

_jobs = None
_scheduler = None


def cron_jobs():
    global _jobs
    if _jobs is None:
        from cron import jobs as module
        _jobs = module
    return _jobs


def cron_scheduler():
    global _scheduler
    if _scheduler is None:
        from cron import scheduler as module
        _scheduler = module
    return _scheduler


class CronProvider:
    """The only provider shape Schedule needs for an immediate run."""

    @staticmethod
    def cron_jobs():
        return cron_jobs()

    @staticmethod
    def cron_scheduler():
        return cron_scheduler()
