---
name: project-governance
description: "Project 管理协议:读 project:// 与 goal://,起草 Project 声明变更,只经 project_upsert 写,再跑 Project/Goal 校验与物化。Trigger: 管理项目声明 / 新建项目 / 更新项目归属 / project_upsert / project materialize。"
version: 1.0.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [project, governance, declaration, manager]
    related_skills: []
---

# project-governance

Project 真相源是 `project/domain.yaml` 指向的 `project/core/*.yaml`。你管理的是项目声明,
不是项目仓库里的运行态。

## 流程

1. 先读 `project://index`、目标项目的 `project://{project}`、`area://index`、`goal://index`。
2. 起草变更时只包含 `slug/title/category/division/area/goals/members/description`。
3. 写入只走 `project_upsert`;不要手改 `exposure`。
4. 写完跑 `python3 oc_app/domains/project/ops/validate_declarations.py`。
5. 需要物化时再跑 `python3 distribution/apply/project_context.py`。

## 红线

- `exposure` 是单向门,不经本管理协议写。
- `area` 必须存在;`goals` 必须引用 active goal。
- `project-learner` 是组合诊断者,不是写 manager。
