# OC 外部 Agent 三档接入与 Adapter 架构

> 📐 设计深挖：本文件记录三档接入与 Adapter 的分析和阶段实现，不是现行架构权威。
> 当前接入合同以[现行 MCP 设计](../design/30-interfaces/mcp.md)及领域公开面为准。

日期：2026-11-07  
状态：详细设计与第一阶段实现；Muse 不在范围内

## 结论

可以用 Adapter 做不同端适配，但必须存在两类 Adapter，不能混成一张“支持 Agent”表：

1. **Entry Adapter** 描述一个产品最高能达到 connected / notified / managed 哪一档，
   决定一句安装引导语后实际走哪些授权步骤；它是数据合同，不执行供应商代码。
2. **Notification Adapter** 只把 OC 的 durable Message 变成供应商能接受的提醒/trigger；
   它不读取业务源事实、不维护 Agent、不拥有 Session。
3. **Session Adapter** 才能创建、中断、续接、归档 Session。现有 Omnigent executable
   Adapter 属于这里，与前两类分开。

统一的是能力语义、事件、凭据边界、安装决策、失败状态和回执；不同产品的 URL、签名、
payload、审核要求和延迟语义全部留在 Core 之外的 Adapter。

## 三档的严格含义

| 档位 | 正向 Agent → OC | 反向 OC → Agent | OC 能控制 Session | 完成事实 |
|---|---|---|---|---|
| connected | MCP + OAuth | 无 | 否 | Agent 通过 OC MCP 写入 |
| notified | MCP + OAuth | 有界提醒或 trigger | 否 | 仍由 Agent 通过 MCP 写入；Provider 200 不是完成 |
| managed | MCP + OAuth | Session 消息/事件 | 仅声明的 Session | Session Provider 回执 + OC 业务事实 |

档位只升不降：notified 必须先 connected，managed 必须具备受控 Session 的稳定 identity、
lifecycle 和授权边界。MCP tools/list、桌面进程在线、历史消息或 webhook 200 均不能证明 managed。

## 最新公开能力摸排

| 目标 | 默认档位 | 可选上限 | 原因与约束 |
|---|---:|---:|---|
| WorkBuddy | notified | notified | Open Platform 可查询本地助理在线状态并向 PC 本地助理发消息；需第三方应用 OAuth2.1、审核和 `user.localassistant.invokable`。返回 message id 只表示消息已创建。[官方 Open API](https://open.workbuddy.cn/docs/openapi) |
| 千问办公 | connected | 条件式 notified | Hooks 能在 `SessionStart`/`UserPromptSubmit` 返回 `additionalContext`，但事件发生前不能唤醒桌面会话。因此只有另行部署并授权 Hook bridge 后才是 next-activity notification。[官方 Hooks](https://help.aliyun.com/zh/qwenwork/qw-hooks)、[Hook 管理 API](https://help.aliyun.com/zh/qwenwork/developer-security-hooks-rules-create-hooks-rules) |
| Grok | connected | connected | Custom MCP 可以正向连接 OC；没有公开的普通 Grok 会话反向通知/控制合同。[官方 Custom MCP](https://docs.x.ai/grok/connectors) |
| Grok Bot | notified | notified | Routine webhook 可接受带 Bearer key 的调用；Automations webhook 使用 Standard Webhooks HMAC。HTTP 200 只表示运行开始。[Bot Routines](https://docs.x.ai/grok-bot/skills-routines-and-automations)、[Webhook 签名](https://docs.x.ai/grok/automations/webhooks) |
| 百度搭子 DuMate | notified | notified（当前） | OpenAPI 可创建 Session、发送 `user.message` event、订阅 SSE。当前 OC Adapter 只向预先声明的专用 Session 发提醒，不拥有该 Session 生命周期；将来另做 ACP/Session Adapter 后再评估 managed。[官方快速开始](https://aca.bce.baidu.com/doc/Dumate/s/Mmtv8sxf3)、[SSE](https://aca.bce.baidu.com/doc/Dumate/s/zmtwub48g) |
| Claude Code / Codex / Pi / Copilot | managed entry | managed entry | 仅通过现有 `oc agent` + Omnigent Host 的声明入口受管；原生裸 CLI/IDE Session 仍不自动接管。 |

## 统一架构

```text
                         ┌── MCP OAuth ───────────────► OC capabilities
Agent / office app ──────┤
                         └── Agent uses Message tools ─► disposition

OC durable Message
    │ committed source truth
    ▼
provider-neutral NotificationFanout
    ├── Web Push (human)
    └── AgentNotificationPublisher
            │ minimal event: notification_id + message_ref + priority
            ▼
       external Adapter route
            ├── WorkBuddy local assistant message
            ├── Grok Bot Standard Webhook
            ├── DuMate Session user.message
            └── QwenWork Hook renderer (next activity only)

Managed path remains separate:
OC ─► Omnigent Session Provider ─► declared Agent Session
```

### 为什么复用 Message

Message 已经是 OC 的 durable、principal-addressed attention authority。通知只发
`message_ref` 和固定指引，不复制 summary/evidence，不让供应商回执修改业务状态。即使 Adapter
超时，Message 已提交且可由 Agent 后续通过 MCP 查询；这符合 OC 负责状态和消息、Agent 负责
工具与执行的产品哲学。

### 事件合同

`oc.agent-notification/1` 包含：

- `notification_id`：由 route id + Message id 确定生成，重试保持稳定；
- `type=oc.message.available`；
- `message_ref`、`priority`、`created_at`；
- 固定的最小 title/instruction；
- `reply.channel=oc-mcp` 以及现有 Message tools。

事件不含 access token、供应商 secret、Message summary、证据正文或 Session id。供应商 Adapter
可以拿自己的配置（如 DuMate 专用 session id），但不能把它写回 Core 事件。

## 安装与授权决策

一句引导语仍指向所选 OC 的 `/api/setup`。合同新增三档定义和 target catalog，Agent 按以下
确定性流程执行：

1. 目标始终先配置一个 `/mcp`，通过 OC OAuth 取得 resource-bound `oc:mcp` 凭据。
2. `default_install_tier=connected` 时停止，不安装 Host、不索取通知凭据。
3. `default_install_tier=notified` 时说明新增的 OC → Provider 权限；用户/管理员同意后，在私有
   部署侧配置 route 与 secret。通知失败不回滚 MCP。
4. 只有 executable Session catalog 中存在适配器且用户明确同意后台执行，才运行
   `oc enroll --managed --confirmed`；办公产品不得走这一分支。
5. `conditional`（千问）默认停止在 connected；仅检测到单独授权的 bridge receipt 后升级。

## 凭据与安全边界

三类凭据完全分离：

- Agent → OC：OC OAuth access/refresh token，仅用于 `/mcp`；
- OC → Provider：WorkBuddy access token、Grok webhook secret 或 DuMate API key；
- OC → Session Provider：Omnigent/其他 Session provider credential。

Route 文件只允许 `credential_env`，禁止 token/secret/key 字段。供应商 endpoint 必须是公网
HTTPS，拒绝 localhost、`.local`、`.internal` 和非 global IP；HTTP redirect 被拒绝，响应有
1 MiB 上限，超时有界。默认产品镜像不包含供应商 Adapter；仅在同时配置 plugin 和绝对路径
route 文件时动态加载，删除扩展后 Core 正常启动。

## 本次落地

- `hands/adapters/entrypoints.json`：三档和五个桌面目标的机器可读目录；
- `/api/setup`：新增 `capability_tiers`、`entry_targets`，Cockpit 校验后展示；
- `AgentNotificationEvent/Publisher/Route`：Core provider-neutral port，失败不伪装成功；
- `NotificationFanout`：同一 durable Message 可通知人和 Agent；
- `integrations/agent_adapters/`：WorkBuddy、Grok Bot、DuMate、Qwen Hook Adapter；
- 可选 plugin/route 配置和 secret-by-environment 强约束；
- Adapter 请求体、Standard Webhooks 精确签名、档位一致性、插件关闭态和设置合同自动测试。

## 尚未伪装成完成的事项

1. WorkBuddy OAuth refresh token 轮换需要商业 Secret Broker；当前 Adapter 接收已轮换的短期
   access token，不把 refresh token 存进 OC ObjectDB。
2. 千问 Hook bridge 的入站身份、pending Message pull 与部署包尚未实现，所以默认仍是
   connected；现有代码只提供安全的 Hook response renderer。
3. 当前 Adapter 调用是提交 Message 后的有界观察器调用；生产规模需要 durable delivery
   outbox/worker、退避重试和 receipt 查询，但不得复制 Message authority。
4. DuMate 若要升级 managed，必须单独实现 create/get/send/interrupt/archive/SSE 的 Session
   Adapter、ownership label、恢复与幂等测试；现有通知 route 不能直接升级。
5. 真实供应商沙盒验收、应用审核和生产 secret 注入是发布门，不以 mock 测试替代。

## 下一阶段顺序

P0：先在供应商沙盒做 WorkBuddy/Grok Bot/DuMate 三条真实 provider-accepted 验收。  
P1：增加通用通知 outbox/worker 与 secret broker，Cockpit 显示 queued/accepted/unknown。  
P2：实现千问独立 Hook bridge；只有真实 next-activity 注入通过后才允许升级档位。  
P3：再评估 DuMate/WorkBuddy ACP 是否值得成为新的 Session Adapter；不要改动三档定义。
