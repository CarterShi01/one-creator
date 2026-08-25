"""Adapter over the existing OC schedule-ownership authority."""

from . import ownership


class FileScheduleOwnership:
    def owner_of(self, job_id: str) -> str | None: return ownership.owner_of(job_id)
    def claim(self, job_id: str, principal_id: str) -> None: ownership.claim(job_id, principal_id)
    def release(self, job_id: str) -> None: ownership.release(job_id)


__all__ = ["FileScheduleOwnership"]
