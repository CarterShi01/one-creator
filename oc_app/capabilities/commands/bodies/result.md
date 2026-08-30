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
    - oc-app://tool/work/task-attempts
    - oc-app://tool/hands/task-session-get
    resources: []
---

# /result — 这个 Task 发生了什么

用当前 Project 和 Task id 读取：

1. Kanboard Task 的目标、描述、状态、依赖和评论。
2. Prefect attempt 的 flow run 引用与最终 signal。
3. 如有关联，读取 Omnigent Session 的 sanitized 状态；不要读取或复制 transcript、文件、终端或凭据。

先给结论，再说明验收是否满足、阻塞或失败原因，以及可追溯的 Task / flow / Session 引用。Provider 没有报告的信息要标为未知，不要推测。
