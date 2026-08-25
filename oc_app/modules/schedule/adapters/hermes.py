"""Anti-corruption adapter for Hermes' physical cron provider."""

from oc_app.platform.connectors import hermes_cron

from . import jobs


class HermesScheduleProvider:
    @staticmethod
    def _configure() -> None:
        jobs.register_cron_jobs(hermes_cron.cron_jobs)

    def list_jobs(self) -> list[dict]:
        self._configure()
        return [jobs.shape_detail(row) for raw in (jobs._jobs().list_jobs(include_disabled=True) or [])
                if (row := jobs._as_dict(raw)) is not None]

    def detail(self, job_id): self._configure(); return jobs.detail(job_id)
    def runs(self, job_id, offset, limit): self._configure(); return jobs.runs(job_id, offset, limit)
    def run_output(self, job_id, filename): self._configure(); return jobs.run_output(job_id, filename)
    def create(self, *args): self._configure(); return jobs.create(*args)
    def update(self, job_id, updates): self._configure(); return jobs.update(job_id, updates)
    def delete(self, job_id): self._configure(); return jobs.delete(job_id)
    def pause(self, job_id, reason): self._configure(); return jobs.pause(job_id, reason)
    def resume(self, job_id): self._configure(); return jobs.resume(job_id)


__all__ = ["HermesScheduleProvider"]
