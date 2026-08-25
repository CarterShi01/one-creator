"""Pure, native checks for WorkExecution's four Card mailbox edges."""

from oc_app.modules.execution.adapters import mailbox
from oc_app.modules.work_plan.domain import cycle_problem


def main() -> int:
    body = "---\ntitle: Demo\n---\n"
    finding = mailbox._append_section(body, "FINDING", "- first", audience="human", append_only=True)
    finding = mailbox._append_section(finding, "FINDING", "- second", audience="human", append_only=True)
    assert finding.count("SECTION:FINDING:BEGIN") == 1
    assert "- first\n- second" in finding
    inherited = mailbox._append_section(finding, "INHERITED", "old", derived=True, replace=True)
    inherited = mailbox._append_section(inherited, "INHERITED", "new", derived=True, replace=True)
    assert "old" not in inherited and "new" in inherited
    projected = mailbox._passthrough({}, [{"card": "A", "text": "- finding"}])
    assert "<!-- from:A -->" in projected and "- finding" in projected
    assert mailbox._board_parts("project/unit") == ("project", "unit")
    try:
        mailbox._board_parts("invalid")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid board was accepted")
    assert cycle_problem([{"depends_on": [1]}, {"depends_on": [0]}])
    assert cycle_problem([{"depends_on": [0]}])
    assert cycle_problem([{"depends_on": []}, {"depends_on": [0]}]) is None
    print("oc_app WorkExecution mailbox: four-edge section semantics pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
