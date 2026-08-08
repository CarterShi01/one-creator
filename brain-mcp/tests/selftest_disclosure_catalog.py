#!/usr/bin/env python3
"""Generated disclosure plane stays in sync with the capability catalog."""

import json
import os
import subprocess
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "brain-mcp"))
import _paths  # noqa: F401,E402

import disclosure_catalog  # noqa: E402


def check(name, cond, detail=""):
    print(("✅" if cond else "❌") + " " + name + (("  — " + str(detail)) if detail else ""))
    return bool(cond)


result = subprocess.run(
    [sys.executable, os.path.join(REPO, "context", "context-ops",
                                  "gen-disclosure-plane.py"), "--check"],
    cwd=REPO, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
)
print(result.stdout.strip())
if result.returncode:
    raise SystemExit(result.returncode)

with open(os.path.join(REPO, ".gen", "disclosure-plane.v1.json"), encoding="utf-8") as stream:
    plane = json.load(stream)

ok = []
domains = {item["domain"]: item for item in plane["l0"]["domains"]}
ok.append(check("L0 includes first-class domains",
                {"team", "project", "goal", "infra", "context", "workitem"} <= set(domains),
                sorted(domains)))
project = plane["l1"]["command_bundles"].get("project")
ok.append(check("L1 /project bundle has resource+mutation projection",
                project and "project://index" in project["resources"]
                and "project_upsert" in project["tools"], project))
ok.append(check("L1 /project bundle carries command metadata",
                project and project.get("command_file") == "team/core/commands/project.md"
                and project.get("argument_hint")
                == "[list | <project> | new <描述> | upsert <project> <变更> | check | materialize <project>]",
                project))
goal = plane["l1"]["command_bundles"].get("ocgoal")
ok.append(check("L1 /ocgoal bundle has area/goal resources",
                goal and {"area://index", "goal://index"} <= set(goal["resources"])
                and {"area_upsert", "goal_upsert"} <= set(goal["tools"]), goal))
ok.append(check("L1 /ocgoal bundle carries command metadata",
                goal and goal.get("command_file") == "team/core/commands/ocgoal.md"
                and "area new" in (goal.get("argument_hint") or ""), goal))
ok.append(check("runtime helper agrees with generated L1 bundle",
                disclosure_catalog.command_bundle("project")["argument_hint"]
                == project["argument_hint"]))
ok.append(check("runtime helper exposes command-visible declare mutation tools",
                set(disclosure_catalog.mutation_tools(
                    domains={"team", "project", "goal"}, command_exposure="l3"))
                == {"team_upsert", "project_upsert", "goal_upsert", "area_upsert"}))
ok.append(check("runtime helper exposes all WorkItem mutation tools",
                set(disclosure_catalog.mutation_tools(domains={"workitem"}))
                == {"workitem_create", "workitem_update", "workitem_accept",
                    "workitem_cancel", "workitem_abandon", "workitem_ledger"}))

raise SystemExit(0 if all(ok) else 1)
