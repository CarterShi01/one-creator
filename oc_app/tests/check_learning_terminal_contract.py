"""The terminal /learn contract must match Team DraftDecision and have no reflux API."""
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def check() -> None:
    learn = (ROOT / "oc_app/capabilities/commands/bodies/learn.md").read_text(encoding="utf-8")
    assert "{kind, title, reason, name, target_scope, body, effect, project}" in learn
    assert "team/governance/methodology/orchestration-schema.md" not in learn
    role = (ROOT / "oc_app/capabilities/workitem/role.py").read_text(encoding="utf-8")
    assert "start-weekly-reflux" not in role
    manifest = json_load(ROOT / "hermes/scheduling/system_jobs/jobs.json")
    assert {row["name"] for row in manifest["jobs"]} == {
        "idea-top3-lark", "oc-learning-report",
    }
    assert manifest["retired"] == [manifest["retired"][0]]
    assert manifest["retired"][0]["name"] == "oc-reflux-reflect"
    print("learning terminal contract: /learn schema and reflux retirement pass")


def json_load(path):
    import json
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    check()
