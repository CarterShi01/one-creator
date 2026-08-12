#!/usr/bin/env python3
"""Progressive-disclosure catalog: the runtime read path matches the
generated Capability Catalog.

## Warning: `.gen/disclosure-plane.v1.json` and its compiler have been removed

That L0/L1 projection had **zero production consumers** -- only its own
compiler and this test file ever read it, while the catalog progressive
disclosure actually runs on is `.gen/domain-capabilities.v1.json` (the
one `kernel/disclosure_catalog.py` reads). A chain that **compiled
itself just to verify itself**, so it was deleted.

**No assertion was lost**: the checks that used to run against
`plane["l0"]/["l1"]` now use `disclosure_catalog`'s equivalent read path
(`domain_summaries()` / `command_bundle()`) instead -- they were always
computing the same thing, which is exactly the evidence that the plane
projection was a duplicate.
"""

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


# The catalog itself doesn't drift (derived artifacts must have --check)
result = subprocess.run(
    [sys.executable, os.path.join(REPO, "domain", "ops",
                                  "gen-domain-capabilities.py"), "--check"],
    cwd=REPO, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
)
print(result.stdout.strip())
if result.returncode:
    raise SystemExit(result.returncode)

ok = []

domains = {item["domain"]: item for item in disclosure_catalog.domain_summaries()}
ok.append(check("L0 覆盖全部一级公民",
                {"team", "project", "goal", "infra", "context", "workitem"} <= set(domains),
                sorted(domains)))

project = disclosure_catalog.command_bundle("project")
ok.append(check("L1 /project 有 resource + mutation 投影",
                project and "project://index" in project["resources"]
                and "project_upsert" in project["tools"], project))
ok.append(check("L1 /project 带 command 元数据",
                project and project.get("command_file") == "team/core/commands/project.md"
                and project.get("argument_hint")
                == "[list | <project> | new <描述> | upsert <project> <变更> | check | materialize <project>]",
                project))

goal = disclosure_catalog.command_bundle("ocgoal")
ok.append(check("L1 /ocgoal 有 area/goal 资源",
                goal and {"area://index", "goal://index"} <= set(goal["resources"])
                and {"area_upsert", "goal_upsert"} <= set(goal["tools"]), goal))
ok.append(check("L1 /ocgoal 带 command 元数据",
                goal and goal.get("command_file") == "team/core/commands/ocgoal.md"
                and "area new" in (goal.get("argument_hint") or ""), goal))

# This is a **closed-set** assertion: one too many or one too few both
# fail it. That's exactly its value -- adding a verb to the command
# surface must be a deliberate change, and this line blocks it from
# sneaking in incidentally. So it "going stale" isn't a defect, it's the
# design; when it goes stale, the right move is to confirm the new verb
# really belongs on the command surface, then update this line.
#
# `focus_update` was added to the closed set: it has
# `command_exposure="l3"` and does have a real command surface --
# `/ocgoal focus` (`team/core/commands/ocgoal.md`'s argument-hint and
# section A). This assertion had been failing for a while because it
# was written before `focus_update` existed and wasn't updated
# alongside it.
ok.append(check("命令可见的 declare mutation 闭集",
                set(disclosure_catalog.mutation_tools(
                    domains={"team", "project", "goal"}, command_exposure="l3"))
                == {"team_upsert", "project_upsert", "goal_upsert", "area_upsert",
                    "focus_update"}))
ok.append(check("WorkItem mutation 全集",
                set(disclosure_catalog.mutation_tools(domains={"workitem"}))
                == {"workitem_create", "workitem_update", "workitem_accept",
                    "workitem_cancel", "workitem_abandon", "workitem_ledger"}))

raise SystemExit(0 if all(ok) else 1)
