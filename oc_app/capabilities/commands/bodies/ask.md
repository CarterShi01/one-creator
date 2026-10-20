---
description: "落地之前校验一个想法与当前 Project 目标、约束和在途 Task 是否一致"
argument-hint: "<一个想法 / 一个问题 / 一句要求>"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/ask
  requirements:
    profiles: []
    operations:
    - oc-app://tool/work/list-tasks
    resources: []
---

# /ask — 先把问题想清楚

先读取当前 Project、父 Project、Tag、关键 Resource、Project Intent 和在途 Task，检查：

- 是否与已有目标或约束冲突；
- 是否与现有 Task 重复；
- 时机、范围和成功标准是否明确；
- 哪些事实仍需用户选择。

提出最多 2–4 个真正会改变方案的问题，然后输出一份可直接交给执行 Agent 的 prompt：包含目标、上下文、边界、验收条件和未决项。

本命令只分析，不创建或修改 Task。
