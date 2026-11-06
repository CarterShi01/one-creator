"""Narrow platform connector for Hermes provider cron facilities.

Hermes owns physical schedules, persistence and delivery.  OC Schedule owns
the business-facing job semantics, authorization and Contexture tools.  No
Hermes Kanban or application-state authority crosses this boundary.
"""
from __future__ import annotations

# The upstream package must be installed explicitly in the native environment.
# No repository discovery, environment path injection or fallback to OC vendor.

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
