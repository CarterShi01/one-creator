"""Anti-corruption adapter for Hermes' remote physical cron provider."""

from hermes.api import schedule_client


class HermesScheduleProvider:
    def list_jobs(self) -> list[dict]:
        return schedule_client.list_jobs()

    def detail(self, job_id): return schedule_client.detail(job_id)
    def runs(self, job_id, offset, limit): return schedule_client.runs(job_id, offset, limit)
    def run_output(self, job_id, filename): return schedule_client.run_output(job_id, filename)
    def create(self, *args): return schedule_client.create(*args)
    def update(self, job_id, updates): return schedule_client.update(job_id, updates)
    def delete(self, job_id): return schedule_client.delete(job_id)
    def pause(self, job_id, reason): return schedule_client.pause(job_id, reason)
    def resume(self, job_id): return schedule_client.resume(job_id)
    def run_now(self, job_id): return schedule_client.run_now(job_id)
    def status(self, job_id=None): return schedule_client.status(job_id)


__all__ = ["HermesScheduleProvider"]
