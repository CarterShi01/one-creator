"""Schedule crosses a private HTTP seam; OC App never imports Hermes cron."""

from __future__ import annotations

import os
import sys
import threading

from hermes.schedule_service import create_server
from oc_app.modules.agent_run.adapters import HermesAgentRuntime
from oc_app.modules.schedule.adapters import HermesScheduleProvider
from oc_app.platform.connectors.hermes_schedule import HermesScheduleError


class FakeBackend:
    def __init__(self) -> None:
        self.job = {
            "id": "daily-1", "name": "Daily", "prompt": "Summarize",
            "schedule": "0 9 * * *", "enabled": True,
        }

    def ready(self): return {"provider": "fake", "cron_store": True}
    def list_jobs(self): return [dict(self.job)]
    def detail(self, job_id): assert job_id == "daily-1"; return dict(self.job)
    def runs(self, job_id, offset, limit):
        return {"job_id": job_id, "runs": [], "total": 0, "offset": int(offset), "limit": int(limit)}
    def run_output(self, job_id, filename):
        return {"job_id": job_id, "filename": filename, "content": "done"}
    def create(self, prompt, schedule, name, deliver, skills, model, provider):
        self.job.update({"prompt": prompt, "schedule": schedule, "name": name or ""})
        return dict(self.job)
    def update(self, job_id, updates): self.job.update(updates); return dict(self.job)
    def delete(self, job_id): return {"ok": True, "job_id": job_id}
    def pause(self, job_id, reason): self.job["enabled"] = False; return dict(self.job)
    def resume(self, job_id): self.job["enabled"] = True; return dict(self.job)
    def run_now(self, job_id): return {"ok": True, "job_id": job_id, "status": "running"}
    def status(self, job_id=None): return {"job_id": job_id, "running_here": bool(job_id)}


def check() -> None:
    server = create_server(("127.0.0.1", 0), backend=FakeBackend(), key="test-key")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    prior_url = os.environ.get("OC_HERMES_SCHEDULE_URL")
    prior_key = os.environ.get("OC_HERMES_SCHEDULE_KEY")
    os.environ["OC_HERMES_SCHEDULE_URL"] = f"http://127.0.0.1:{server.server_port}"
    os.environ["OC_HERMES_SCHEDULE_KEY"] = "test-key"
    try:
        provider = HermesScheduleProvider()
        assert provider.list_jobs()[0]["id"] == "daily-1"
        assert provider.detail("daily-1")["prompt"] == "Summarize"
        assert provider.runs("daily-1", 2, 5)["offset"] == 2
        assert provider.run_output("daily-1", "run.md")["content"] == "done"
        assert provider.create("New", "@daily", "Changed", None, [], None, None)["name"] == "Changed"
        assert provider.update("daily-1", {"name": "Updated"})["name"] == "Updated"
        assert provider.pause("daily-1", None)["enabled"] is False
        assert provider.resume("daily-1")["enabled"] is True
        assert provider.delete("daily-1")["ok"] is True

        runtime = HermesAgentRuntime()
        assert runtime.dispatch_schedule("daily-1")["status"] == "running"
        assert runtime.schedule_status("daily-1")["running_here"] is True

        os.environ["OC_HERMES_SCHEDULE_KEY"] = "wrong-key"
        try:
            provider.list_jobs()
        except HermesScheduleError as error:
            assert error.code == "schedule-provider-unauthorized"
        else:
            raise AssertionError("Schedule Provider accepted a wrong bearer key")

        # The client/server contract test uses a fake backend: OC App must not
        # gain a hidden in-process dependency on Hermes' private cron package.
        assert "cron" not in sys.modules
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        if prior_url is None:
            os.environ.pop("OC_HERMES_SCHEDULE_URL", None)
        else:
            os.environ["OC_HERMES_SCHEDULE_URL"] = prior_url
        if prior_key is None:
            os.environ.pop("OC_HERMES_SCHEDULE_KEY", None)
        else:
            os.environ["OC_HERMES_SCHEDULE_KEY"] = prior_key


if __name__ == "__main__":
    check()
    print("oc_app Schedule transport: remote provider/auth/no-local-cron checks pass")
