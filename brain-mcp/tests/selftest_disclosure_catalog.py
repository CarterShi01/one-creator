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
goal = plane["l1"]["command_bundles"].get("ocgoal")
ok.append(check("L1 /ocgoal bundle has area/goal resources",
                goal and {"area://index", "goal://index"} <= set(goal["resources"])
                and {"area_upsert", "goal_upsert"} <= set(goal["tools"]), goal))
ok.append(check("runtime helper agrees with generated L1 bundle",
                disclosure_catalog.command_bundle("project")["resources"] == project["resources"]))

raise SystemExit(0 if all(ok) else 1)
