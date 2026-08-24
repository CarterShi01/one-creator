"""Hermes interactive runs are OC App-owned and principal fenced."""

from __future__ import annotations

from contexture import Principal

from oc_app.integrations.hermes import gateway, runs


def _principal(subject: str, *, founder: bool = False, projects=()) -> Principal:
    return Principal(
        subject=subject,
        scopes=frozenset({"oc:founder"} if founder else ()),
        claims={"projects": tuple(projects), "founder": founder},
    )


def check() -> None:
    founder = _principal("founder-a", founder=True)
    partner = _principal("partner-a", projects=("alpha",))
    stranger = _principal("partner-b", projects=("alpha",))
    originals = {
        "start_run": gateway.start_run,
        "get_run": gateway.get_run,
        "respond_approval": gateway.respond_approval,
        "ensure_pump": runs._ensure_pump,
    }
    runs._JOURNALS.clear()
    calls = []
    try:
        gateway.start_run = lambda message, **kwargs: {
            "run_id": "run_1", "status": "started", "session_id": kwargs.get("session_id"),
        }
        gateway.get_run = lambda run_id: {
            "run_id": run_id, "status": "running",
            "metadata": {"principal": "founder-a", "allowed_projects": []},
        }
        gateway.respond_approval = lambda *args: calls.append(args) or {"ok": True}
        runs._ensure_pump = lambda *_args, **_kwargs: None

        started = runs.start(
            "inspect", principal=founder, session_id="s_1",
            action_target_ref="project://one-creator",
        )
        assert started["run_id"] == "run_1" and started["status"] == "running"
        assert runs._JOURNALS["run_1"]["owner"] == "founder-a"

        runs._append("run_1", {"event": "approval.request", "payload": {}})
        observed = runs.observe("run_1", "0", principal=founder)
        assert observed["cursor"] == "1"
        assert observed["events"][0]["payload"]["approval_id"] == "approval_1"

        try:
            runs.observe("run_1", "0", principal=stranger)
        except PermissionError:
            pass
        else:
            raise AssertionError("another principal observed a foreign Agent Run")

        runs.approve("run_1", "approval_1", "once", principal=founder)
        assert calls == [("run_1", "approval_1", "once")]
        try:
            runs.approve("run_1", "approval_1", "once", principal=founder)
        except gateway.GatewayInvalid:
            pass
        else:
            raise AssertionError("approval replay was accepted")

        try:
            runs.start(
                "inspect", principal=partner,
                action_target_ref="project://not-allowed",
            )
        except PermissionError:
            pass
        else:
            raise AssertionError("partner started an Agent Run for another project")

        gateway.start_run = lambda message, **kwargs: {
            "run_id": "run_2", "status": "running",
        }
        allowed = runs.start(
            "inspect", principal=partner, action_target_ref="project://alpha",
        )
        assert allowed["run_id"] == "run_2"

        # Journal restart recovery trusts only provider metadata stamped by OC App.
        runs._JOURNALS.clear()
        gateway.get_run = lambda run_id: {
            "run_id": run_id, "status": "running",
            "metadata": {"principal": "partner-a", "allowed_projects": ["alpha"]},
        }
        assert runs.status("run_2", principal=partner)["status"] == "running"
        try:
            runs.status("run_2", principal=stranger)
        except PermissionError:
            pass
        else:
            raise AssertionError("provider metadata recovery ignored owner")
    finally:
        gateway.start_run = originals["start_run"]
        gateway.get_run = originals["get_run"]
        gateway.respond_approval = originals["respond_approval"]
        runs._ensure_pump = originals["ensure_pump"]
        runs._JOURNALS.clear()


def main() -> int:
    check()
    print("oc_app Hermes Agent Runs: owner/project/replay fencing passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
