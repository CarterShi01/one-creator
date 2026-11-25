"""What the Schedules component offers its HTTP and MCP adapters."""

from __future__ import annotations


class ScheduleConflict(RuntimeError):
    """A schedule changed between read and write."""


__all__ = ["ScheduleConflict"]
