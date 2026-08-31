---
description: "列出当前 Project 中真正需要人处理的 Task 和团队草案"
argument-hint: "(通常直接回车)"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/next
  requirements:
    profiles: []
    operations:
    - oc-app://tool/work/list-tasks
    - oc-app://tool/work/ready-tasks
    - oc-app://tool/work/task-attempts
    - oc-app://tool/team/ops/govern/list-drafts
    resources: []
---

# /next — 现在轮到人什么

读取当前 Project 的 Task：

1. 优先显示 `blocked` Task，并说明已有评论中的阻塞原因。
2. 显示 `manual + ready` Task。
3. 对 `automatic + running` Task 读取 attempts；只有 Omnigent Session 等待 elicitation、失败或长时间无进展时才上浮。
4. 最后列出待决的 Team draft。

如果没有任何需要人的事项，明确回答“当前没有需要你处理的事项”。不要把普通的自动执行中状态、Provider 内部事件或旧 Runner 概念暴露给用户。
