# 使用外部 Agent 与自动化

OC 不内置聊天 Agent。你可以在自己选择的 Agent 中使用模型、会话、MCP、Connector 和工作目录；Agent
通过公开 OC MCP/HTTP 读取 Project/Work/Team，领取工作并提交进度、结果和证据。换 Agent 不会复制业务事实。

## 在 Agent 中工作

1. 从“系统 → 接入与权限 → ＋ 接入 Agent”复制一句引导语；
2. Agent 读取所选 OC 的安装合同，先完成 MCP OAuth，再按 `connected/notified/managed` 能力分流；
3. 打开目标 Project/Role，先读当前状态和约束，再执行；
4. 跨 Session 的工作写入 Task/Context，完成后提交 findings、artifact 和 acceptance evidence；
5. Agent 离线或切换时，OC 保留业务状态与 observation，不伪装成仍在线。

OC 中的 Team Tool 只说明何时使用某类工具、预期证据和安全边界。真正的 MCP endpoint、credential、
Session 和调用日志由 Agent 自己拥有。

详细的安装分流、产品支持范围和完成标准见[接入 Agent 和机器](02-connect-machine.md)。

## 自动化

“自动化”管理受治理的 schedule、RunIntent 和外环状态。OC 负责判断何时可运行、开放 claim、lease、
retry、pause/resume、HITL 与完成条件；Agent 负责模型推理和实际工具调用。

- 创建或修改 schedule 前先确认 owner、Project scope、输入、频率和停止条件；
- `requested` 只表示 OC 已发布控制意图，收到 Agent ack/observation 前不能当作已经执行；
- Agent 不可达时 Run 保持 queued/stale/blocked，并显示缺失证据；
- 同一工作只允许一个有效 lease，避免两个 Agent 重复执行；
- 结果必须回到对应 owner，不能只留在 Agent transcript。

## Agent 收到 OC 提醒后

支持 `notified` 的 Agent 收到的是“OC 中有一条 durable Message”的最小提醒，不是完整任务副本。Agent 应使用 OC MCP 读取 Message，展示需要处理的事实，再把已读、稍后处理或确认写回 OC。Provider 接受消息或启动 Automation 只表示提醒已送达，不表示 Task、审批或自动化已经完成。

如果通知失败，原 Message 仍保留在 OC，可以从“今天”或 Agent 的 MCP Message 能力继续处理。`connected` Agent 不会被 OC 主动唤醒；千问办公的条件式 Hook 要等下一次 Session 或用户提示。

## Agent 媒体能力

语音采集、转写、朗读、对应模型 key 和媒体 MCP 都由 Agent 自己连接、授权和保存。OC Core 不提供
Speech endpoint，也不替 Agent relay 音频。OC 的提醒只指向可恢复的业务对象，不携带 Provider 私有会话或媒体内容。

## 成功标准

- Core 在没有任何特定 Agent、模型 key 或外部 MCP 时仍能启动和管理业务事实；
- Agent 可以替换，Project/Task/审批/结果引用保持不变；
- MCP、通知和 Session 管控分别显示真实状态，不把低档能力冒充成高档能力；
- 自动化状态由 claim、ack、observation 和 receipt 支撑，不从进程名或聊天文本猜测；
- 模型、Session、Workspace、MCP 和 Connector 始终留在 Agent 边界。

下一步：需要实时做事时进入[交互式 Agent](08-interactive-work.md)；目标和验收已明确时进入
[自动执行](09-automatic-work.md)；发生异常时按[诊断与恢复](13-recovery.md)逐层检查。
