"""Opt-in legacy physical job shaping; not part of OC Schedule authority."""
from hermes.compat.oc_app.modules.schedule.adapters import jobs
from oc_app.modules.schedule.domain import CronInvalid

def check():
    assert jobs.check_job_id("daily-digest") == "daily-digest"
    for value in ("", ".", "..", "../escape", "a/b", "x" * 65):
        try:
            jobs.check_job_id(value)
        except CronInvalid:
            pass
        else:
            raise AssertionError(value)
    shaped = jobs.shape_detail({"id": "job-1", "prompt": "secret", "workdir": "/private",
        "repeat": {}, "project_ref": "project://one-creator", "profile_ref": "team://role/architect",
        "last_session_ref": "omnigent-session://session-1", "owner_ref": {"unsafe": True}})
    assert shaped["prompt"] == "secret"
    assert not {"workdir", "repeat", "owner_ref"}.intersection(shaped)
    assert shaped["project_ref"] == "project://one-creator"
    assert shaped["profile_ref"] == "team://role/architect"
    assert shaped["last_session_ref"] == "omnigent-session://session-1"

if __name__ == "__main__":
    check()