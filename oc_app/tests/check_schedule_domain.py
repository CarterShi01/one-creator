"""Schedule keeps provider jobs physical and OC ownership fail-closed."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from oc_app.domains.schedule.errors import CronInvalid
from oc_app.domains.schedule.infrastructure import jobs, ownership


class FakeJobs:
    OUTPUT_DIR = ""


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-schedule-") as directory:
        prior = os.environ.get("OC_PLATFORM_ROOT")
        os.environ["OC_PLATFORM_ROOT"] = directory
        try:
            FakeJobs.OUTPUT_DIR = str(Path(directory) / "runs")
            jobs.register_cron_jobs(lambda: FakeJobs)
            assert jobs.check_job_id("daily-digest") == "daily-digest"
            for value in ("", ".", "..", "../escape", "a/b", "x" * 65):
                try:
                    jobs.check_job_id(value)
                except CronInvalid:
                    pass
                else:
                    raise AssertionError(value)
            shaped = jobs.shape_detail({"id": "job-1", "prompt": "secret", "workdir": "/private", "repeat": {}})
            assert shaped["prompt"] == "secret"
            assert "workdir" not in shaped and "repeat" not in shaped
            ownership.claim("job-1", "founder")
            assert ownership.owned_by("job-1", "founder")
            assert not ownership.owned_by("job-1", "member")
            assert ownership.owner_of("unclaimed") is None
            ownership.release("job-1")
            assert ownership.owner_of("job-1") is None
        finally:
            if prior is None:
                os.environ.pop("OC_PLATFORM_ROOT", None)
            else:
                os.environ["OC_PLATFORM_ROOT"] = prior


if __name__ == "__main__":
    check()
    print("oc_app Schedule domain: provider boundary and ownership gates pass")
