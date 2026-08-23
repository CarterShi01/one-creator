"""Native fixed reflux producer contract: no Brain or generic workflow engine."""
from __future__ import annotations

from types import SimpleNamespace

from oc_app.use_cases.work_lifecycle import reflux


def check() -> None:
    calls, rotations = [], []
    original_create, original_bind, original_plan = reflux.create_workitem, reflux._bind, reflux.commit_plan
    channels = SimpleNamespace(workitem_repository=SimpleNamespace(item=lambda ref: SimpleNamespace(ref=ref)),
                               workitem_created_by_ref="principal://founder", workitem_clock=lambda: "now",
                               project_repository=SimpleNamespace(project=lambda _slug: object()))
    try:
        def create(_repository, **kwargs):
            calls.append(("create", kwargs))
            return {"ref": "workitem://one-creator/%s" % kwargs["request_id"], "deduped": False}

        def bind(_channels, item):
            calls.append(("bind", item.ref))
            return {"id": item.ref.rsplit("/", 1)[-1]}

        def plan(_channels, **kwargs):
            calls.append(("plan", kwargs))
            return {"ok": True, "tasks": {"reflect": "T-1"}}

        reflux.create_workitem, reflux._bind, reflux.commit_plan = create, bind, plan
        result = reflux.start(channels, run_id="weekly:2026-W34", groups={"qa": "two", "dev": "one"},
                              rotate=lambda: rotations.append("rotated") or "shipped/week.md")
        creates = [row[1] for row in calls if row[0] == "create"]
        plans = [row[1] for row in calls if row[0] == "plan"]
        assert [entry["request_id"].split(":")[-1].split("-", 1)[0] for entry in creates] == ["dev", "qa"]
        assert all(entry["execution_policy"]["workflow_ref"] == "workflow://oc-reflux-reflect-weekly" for entry in creates)
        assert all(entry["workflow_ref"] == "workflow://oc-reflux-reflect-weekly" for entry in plans)
        assert result["groups"] == 2 and rotations == ["rotated"]

        rotations.clear()
        try:
            reflux.start(channels, run_id="weekly", groups={"dev": "x"}, rotate=lambda: None)
        except RuntimeError as error:
            assert str(error) == "pending-archive-failed"
        else:
            raise AssertionError("missing archive acknowledgement was accepted")
    finally:
        reflux.create_workitem, reflux._bind, reflux.commit_plan = original_create, original_bind, original_plan


def main() -> int:
    check()
    print("oc_app reflux producer: fixed native fanout and rotate-last contract passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
