---
name: goal-governance
description: "Goal/Area 管理协议:读 goal:// 与 area://,起草注意力声明变更,只经 goal_upsert/area_upsert 写,保持 budget/status 人工边界。Trigger: 管理目标 / 新建 goal / 新建 area / 调整焦点 / ocgoal。"
version: 1.0.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [goal, area, governance, declaration, manager]
    related_skills: []
---

# goal-governance

Goal domain 管 OC 的 Area、Goal 与 Focus。Area 是长期注意力分母;Goal 是阶段性结果。

## 流程

1. 先读 `goal://focus`、`area://index`、`goal://index`,涉及项目时再读 `project://index`。
2. Goal 变更只经 `goal_upsert`;Area 变更只经 `area_upsert`。
3. 写完跑 `uv run python oc_app/domains/goal/ops/validate_declarations.py`。
4. 涉及 Project 链路时跑 `python3 oc_app/domains/project/ops/validate_declarations.py`。

## 红线

- `budget` 和 `status` 不由 agent 写。
- 不把当前对话线程的 goal 当成 OC Goal。
- Focus 是创始人的主线表达;没有明确要求时只审查,不改写。
