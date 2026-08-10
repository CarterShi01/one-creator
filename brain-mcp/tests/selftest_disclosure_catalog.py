#!/usr/bin/env python3
"""渐进披露名录:运行期读法与生成的 Capability Catalog 一致。

## ⚠️ 2026-08-08(ADR 0101):`.gen/disclosure-plane.v1.json` 与它的编译器已删

那份 L0/L1 投影**零生产消费者** —— 只有它自己的编译器和本文件读它,而渐进披露真正在用的
名录是 `.gen/domain-capabilities.v1.json`(`kernel/disclosure_catalog.py` 读的就是它)。
一条**自己编给自己校验**的链,删掉。

**断言一条没丢**:原先基于 `plane["l0"]/["l1"]` 的检查,现在改用 `disclosure_catalog`
的同名读法(`domain_summaries()` / `command_bundle()`)—— 它们本来就算的是同一件事,
那正是「plane 是重复品」的证据。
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


# 名录本身不漂(派生物必须有 --check)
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

# 这是一条**闭集**断言:多一个少一个都红。那正是它的价值 —— 往命令面上加动词
# 必须是有意的一次改动,顺手加进来会被这一行拦住。所以它"会过期"不是缺陷,
# 是设计;过期时该做的是确认新动词确实该上命令面,然后更新这一行。
#
# ★ 2026-08-11 加入 `focus_update`:它 `command_exposure="l3"` 且确有命令面 ——
#   `/ocgoal focus`(`team/core/commands/ocgoal.md` 的 argument-hint 与 A 节)。
#   此前这条一直红着,因为断言写在 `focus_update` 出现之前,没跟着更新。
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
