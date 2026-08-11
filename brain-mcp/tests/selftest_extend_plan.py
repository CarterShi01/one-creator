#!/usr/bin/env python3
"""Backlog planner graph direction and create-or-extend routing."""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402

import backlog_backend as B  # noqa: E402
import kanban_backlog_facade as F  # noqa: E402
import memory_space  # noqa: E402
import plan_tools as PT  # noqa: E402


def main():
    if not B.binary():
        print("SKIP Backlog planner integration: backlog binary is unavailable")
        return 0
    root = tempfile.mkdtemp(prefix="oc-plan-backlog-")
    old_memory = os.environ.get("OC_MEMORY_ROOT")
    os.environ["OC_MEMORY_ROOT"] = root
    results = []

    def check(name, condition, detail=""):
        results.append(bool(condition))
        print(("PASS " if condition else "FAIL ") + name + ((" — " + str(detail)) if detail else ""))

    try:
        B.register_memory_space(projects=memory_space.projects, units=memory_space.units,
                                unit_dir=memory_space.unit_dir)
        PT.register_roster_port(lambda: ["dev"])
        board = "one-creator/wi_plan-fresh"
        project, unit = board.split("/", 1)
        assert B.init_unit(project, unit).get("ok")
        root_card = F.create("ROOT", assignee="dev", board=board, triage=True)
        root_id = root_card["id"]

        first = PT.plan_for_root([{"title": "A", "assignee": "dev"}],
                                 board=board, root_id=root_id, root_assignee="dev")
        a = (first.get("staged") or [{}])[0].get("id")
        root_after = F.get(root_id, board=board)
        check("first plan moves root from triage and creates A", first.get("mode") == "decompose" and a)
        check("root is downstream of A", root_after.get("dependencies") == [a], root_after)
        check("independent A is ready", F.get(a, board=board).get("status") == "ready")

        second = PT.extend_plan([{"title": "B", "assignee": "dev"}],
                                board=board, root_id=root_id)
        b = (second.get("staged") or [{}])[0].get("id")
        dependencies = set(F.get(root_id, board=board).get("dependencies") or [])
        check("append creates B without making it depend on root",
              b and root_id not in (F.get(b, board=board).get("dependencies") or []))
        check("append preserves A and makes root depend on B", dependencies == {a, b}, dependencies)
        check("independent B is ready", F.get(b, board=board).get("status") == "ready")

        third = PT.extend_plan([
            {"title": "C", "assignee": "dev"},
            {"title": "D", "assignee": "dev", "depends_on": [0]},
        ], board=board, root_id=root_id)
        staged = {card["title"]: card for card in third.get("staged") or []}
        c, d = staged.get("C", {}).get("id"), staged.get("D", {}).get("id")
        check("sibling dependency direction is D depends on C",
              F.get(d, board=board).get("dependencies") == [c])
        check("C ready while D waits", F.get(c, board=board).get("status") == "ready"
              and F.get(d, board=board).get("status") == "todo")
        check("root completion sink covers every child",
              set(F.get(root_id, board=board).get("dependencies") or []) == {a, b, c, d})

        F.set_status(root_id, "done", board=board)
        terminal = PT.extend_plan([{"title": "E", "assignee": "dev"}],
                                  board=board, root_id=root_id)
        check("terminal root rejects append loudly", bool(terminal.get("error")), terminal)
    finally:
        shutil.rmtree(root, ignore_errors=True)
        if old_memory is None:
            os.environ.pop("OC_MEMORY_ROOT", None)
        else:
            os.environ["OC_MEMORY_ROOT"] = old_memory

    passed = sum(results)
    print("selftest_extend_plan: %d passed, %d failed" % (passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
