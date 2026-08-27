"""Anti-corruption adapter for Hermes' remote physical cron provider."""

from oc_app.platform.connectors import hermes_schedule


class HermesScheduleProvider:
    def list_jobs(self) -> list[dict]:
        return hermes_schedule.list_jobs()

    def detail(self, job_id): return hermes_schedule.detail(job_id)
    def runs(self, job_id, offset, limit): return hermes_schedule.runs(job_id, offset, limit)
    def run_output(self, job_id, filename): return hermes_schedule.run_output(job_id, filename)
    def create(self, *args): return hermes_schedule.create(*args)
    def update(self, job_id, updates): return hermes_schedule.update(job_id, updates)
    def delete(self, job_id): return hermes_schedule.delete(job_id)
    def pause(self, job_id, reason): return hermes_schedule.pause(job_id, reason)
    def resume(self, job_id): return hermes_schedule.resume(job_id)


__all__ = ["HermesScheduleProvider"]
