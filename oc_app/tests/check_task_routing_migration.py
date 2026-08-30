"""Legacy Task routing migration derives Hand from Team Profile."""

from automation.migrate_task_routing import report


class Work:
    def __init__(self) -> None:
        self.task = {
            "id": "9", "revision": "r1", "assignee": "automation-operator",
            "execution": {"mode": "automatic", "hand": None,
                          "lane_ref": "beijing-pi", "hand_ref": None,
                          "host_selector": None},
        }

    def list_tasks(self, project, include_archived=False, limit=1000):
        return {"tasks": [self.task]}

    def update_task(self, project, task_id, **arguments):
        assert arguments == {
            "assignee": "automation-operator", "execution_mode": "automatic",
            "expected_revision": "r1",
        }
        self.task = {**self.task, "revision": "r2",
                     "execution": {"mode": "automatic", "hand": "pi"}}
        return {"task": self.task}


def main() -> int:
    work = Work()
    assert len(report(["demo"], work=work)["candidates"]) == 1
    result = report(["demo"], work=work, apply=True)
    assert result["updates"] == 1
    assert result["candidates"][0]["new_execution"] == {
        "mode": "automatic", "hand": "pi",
    }
    work.task = {**work.task, "revision": "r3", "assignee": None,
                 "execution": {"mode": "automatic", "hand": None,
                               "lane_ref": "legacy"}}
    assert report(["demo"], work=work)["problems"]
    assert report(["demo"], work=work,
                  default_assignee="automation-operator")["candidates"]
    print("Task routing migration: legacy routing becomes Profile Hand snapshot")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
