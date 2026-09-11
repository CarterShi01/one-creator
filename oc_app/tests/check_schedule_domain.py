"""Schedule keeps provider jobs physical and OC ownership fail-closed."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from oc_app.modules.schedule.domain import CronInvalid
from oc_app.modules.schedule.adapters import jobs, ownership


class FakeJobs:
    OUTPUT_DIR = ""


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-schedule-") as directory:
        from oc_app.bootstrap.storage import storage_runtime
        from oc_app.bootstrap.owner_import import initialize_empty
        from oc_app.modules.schedule.adapters.ownership import SqlScheduleOwnership
        runtime = storage_runtime(Path(directory) / 'oc.db')
        runtime.initialize()
        initialize_empty(dataset='schedule', factory=runtime.relational)
        ownership = SqlScheduleOwnership(factory=runtime.relational)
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
            shaped = jobs.shape_detail({
                "id": "job-1", "prompt": "secret", "workdir": "/private", "repeat": {},
                "project_ref": "project://one-creator", "profile_ref": "team://role/architect",
                "last_session_ref": "omnigent-session://session-1", "owner_ref": {"unsafe": True},
            })
            assert shaped["prompt"] == "secret"
            assert "workdir" not in shaped and "repeat" not in shaped
            assert shaped["project_ref"] == "project://one-creator"
            assert shaped["profile_ref"] == "team://role/architect"
            assert shaped["last_session_ref"] == "omnigent-session://session-1"
            assert "owner_ref" not in shaped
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
