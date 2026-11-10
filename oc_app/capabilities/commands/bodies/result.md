---
description: "按 Task 和实际运行引用解释执行结果"
argument-hint: "<task-id>"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/result
  requirements:
    profiles: []
    operations:
    - oc-app://tool/work/get-task
    - oc-app://tool/work/task-lease
    resources: []
---

# /result — 这个 Task 发生了什么

用当前 Project 和 Task id 读取：

1. Work Task 的目标、描述、状态、依赖和评论。
2. Task 的执行租约：每一次尝试由哪个 Agent 持有、如何结束，以及进展时间线、提问与回答。
3. Task Context 里的 `findings.md` 与 `acceptance.md`。

先给结论，再说明验收是否满足、阻塞或失败原因，以及可追溯的 Task 与租约引用。Agent 没有汇报的信息要标为未知，不要推测；OC 不保存 Agent 的对话、文件或终端。
