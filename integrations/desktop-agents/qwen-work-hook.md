# QwenWork next-activity notification

千问办公没有已公开的 OC → 当前桌面会话实时发消息接口。企业 Hooks 可以在
`SessionStart` 与 `UserPromptSubmit` 调用一个 HTTPS bridge，并把返回的
`hookSpecificOutput.additionalContext` 注入本次活动。

因此该路径只在以下条件全部满足时算 `notified`：

1. 企业管理员允许并创建对应 Hook policy；
2. Hook bridge 有独立于 MCP OAuth 的入站凭据；
3. bridge 按 principal 读取待处理的 durable OC Message，并调用
   `QwenWorkHookAdapter.render()`；
4. 注入内容只含 Message ref 和“通过 OC MCP 读取”的指引；
5. Agent 通过 MCP 写回 Message disposition。

没有这些条件时保持 `connected`。Hook 只有在下一次 Session/用户提示发生时才运行，
不保证实时唤醒，也不提供 live Session 的 start/interrupt/fork/control。
