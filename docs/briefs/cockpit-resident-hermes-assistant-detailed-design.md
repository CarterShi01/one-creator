# Cockpit「助理」与 Resident Hermes 收口详细设计

> 状态：已确认目标，实施中。
>
> 基线：`master@c4e96dce`（2026-08-31）。执行顺序见
> [`cockpit-resident-hermes-assistant-implementation-plan.md`](cockpit-resident-hermes-assistant-implementation-plan.md)。
>
> 决策输入：ADR [0120](../adr/0120-three-usage-lines-and-resident-hermes-terminal-position.md)、
> [0122](../adr/0122-omnigent-runtime-plane-direct-workbench-and-managed-session-role.md)、
> [0125](../adr/0125-brain-hands-resident-hermes-substrate-vertical-ownership.md)，以及 2026-08-31
> 关于“Omnigent 可以问 OC 问题，但 Cockpit 页内问题必须由常驻 Hermes 回答”的确认。

---

## 0. 最终裁定

Cockpit 新增唯一一级入口「助理」，收口三个属于同一常驻主体的使用面：

1. **对话**：用户在 Cockpit 页面内与唯一 Resident Hermes 的普通原生 Session 对话；
2. **自动化**：管理由 OC Schedule 授权、Hermes 原生 scheduler 实际保存和触发的定期事项；
3. **能力与连接**：查看 Resident Hermes 自有组件，以及它消费的 Connector、MCP、推理、网络等共享依赖。

Omnigent「工作台」继续保留为独立一级入口。Omnigent Session 可以通过 OC MCP 询问和操作 OC，
但它是通用交互式 Hand；Cockpit「助理」的问答则固定落到常驻 Hermes。二者共享 OC App 业务门面，
不共享 Session authority，也不互相替代。

目标不恢复历史上的 `oc-cockpit` profile、第二个 `hermes-cockpit` 容器或 Panel 本地 LLM。
Cockpit 只是 Resident Hermes 的一个受认证入口；WebUI、IM、cron 和 Cockpit 对话仍属于同一个 Resident。

## 1. 为什么要收口

当前一级导航把「发起」「自动化」「空间 → 基础设施」分开，用户必须先理解实现结构，才能找到同一个
常驻助理的能力。更严重的是，当前「发起」把所有 Agent 行动导向 Omnigent，导致 ADR 0120 所规定的
Cockpit Action Chat 路径消失。

收口依据不是“代码都叫 Hermes”，而是共同的用户心智模型：

- 对话是向秘书交代和询问；
- 自动化是秘书替用户长期记住并按时执行；
- Connector/Component 是秘书能够查、答、做所依赖的器官；
- 健康和故障是秘书自身的可用状态。

UI 收口不等于代码所有权吞并。OC 业务语义仍归 owner Module，共享基础设施仍归 Substrate，
Provider Home 仍由 Storage custody。助理页只建立按 `resident-hermes` 消费关系生成的投影。

## 2. 目标信息架构

### 2.1 一级导航

目标一级导航顺序：

1. 今日
2. 助理
3. 工作台
4. 空间
5. 文件
6. 知识
7. 系统与设置

原一级「发起」和「自动化」退出一级导航；其能力进入「助理」。`act`、`cron` 旧 URL 在迁移期
重定向到 `assistant&assistant=chat|automation`，避免书签和通知入口失效。

### 2.2 助理二级导航

| Tab | 用户问题 | 数据与行为来源 |
|---|---|---|
| 对话 | “现在帮我查/答/做这件事” | Resident Hermes native Session + live run |
| 自动化 | “以后什么时候替我做什么” | OC Schedule application + Hermes physical scheduler |
| 能力与连接 | “助理会什么、依赖什么、哪里坏了” | Operations component catalog 的 Hermes-owned/consumed 投影 |

状态不单独复制成第四套库存。每个 Tab 在自身上下文显示状态摘要；「能力与连接」提供完整诊断入口，
全系统状态仍留在「系统与设置」。

### 2.3 原「发起」内容拆分

- `runtime: agent` 的开放式行动成为助理对话的 prompt seed，进入普通 Resident Session；
- `runtime: deterministic` 和 `direct_commit` 继续走既有 OC App Human HTTP 写路；
- 确定性动作可以作为助理页快捷方式出现，但点击后不得伪装成一次 Agent 推理；
- 新建 Project、记录 Notebook 等动作仍由各自 owner Module 判权和写入。

## 3. 目标运行拓扑

```text
Browser
  │ Cockpit HttpOnly account session
  ▼
Cockpit Panel / BFF
  │ forward the caller credential; bound payload/cursor only
  ▼
OC App Assistant HTTP adapter
  │ authenticate principal; authorize assistant use; compile server-side metadata
  ▼
Resident Hermes private API :8643
  │ ordinary native Session in the one Provider Home
  ├── shell / files / subagents / native cron / approvals
  └── OC App MCP (${OC_APP_BASE_URL}/mcp, scoped credential)
          ▼
      OC owner Modules
```

这条线路与 Workbench 平行：

```text
Browser ──direct──► Omnigent Server ──► any interactive Hand ──MCP──► OC App
```

两条线路都能碰 OC，但前者回答“Cockpit 里的常驻助理”，后者回答“我正在操作哪个交互式 Agent Session”。

## 4. Session 与事实所有权

### 4.1 Hermes 是唯一 Session authority

- `session_id` 由 Hermes 创建并持久化在正式 Provider Home；
- transcript、title、usage、pending approval/clarification、run event 和继续对话语义由 Hermes 提供；
- Cockpit 只保存当前选中的 opaque `session_id` 到 URL 或本地 UI 状态；
- OC App 不建立 conversation 表，不复制 transcript，不以本地 run journal 宣称权威；
- Panel 不建立 Session 索引、不解析模型文本、不保存流事件。

如果上游 API 暂时只能从 run 返回 session id，Adapter 可以返回它，但不得另造第二个 Cockpit session id。
刷新后的恢复由 Hermes 的 session/run 查询和 replay cursor 完成。

### 4.2 普通 Resident Session

Cockpit 创建的 Session 使用 Resident 的默认身份和基础配置：

- 与 Hermes WebUI 共用一个 Agent/Home/SOUL/Memory；
- 不指定 `oc-cockpit` 或 `personal-assistant` profile；
- 不启动第二个 Resident 进程；
- 不允许浏览器选择 profile、provider、toolsets、model 或任意 workspace；
- 可由服务端附加有界、非 prompt 的入口 metadata，例如 `surface=cockpit`、principal ref 和 target ref。

`personal-assistant` 可以作为 Team 中可显式调用的角色继续存在，但不得再声称它是 Cockpit 默认 Session
的技术前提。默认秘书人格属于 Resident SOUL。

### 4.3 一轮与一个 Session

- 首次发送：创建或采用一个 Hermes Session，并启动第一轮 run；
- 继续发送：对同一 `session_id` 启动 follow-up turn；
- 当前轮运行中：支持 Hermes 原生 steer/queue；
- stop、approval、clarification 必须由拥有该 pending request 的同一 run 处理；
- 终态只表示一轮结束，不关闭 Session。

## 5. HTTP 合同

浏览器只访问 Panel：

```text
GET  /api/assistant/capabilities
GET  /api/assistant/sessions
GET  /api/assistant/sessions/:session_id
POST /api/assistant/turns              # optional session_id; absent means create native Session
GET  /api/assistant/runs/:run_id
GET  /api/assistant/runs/:run_id/events?cursor=...
POST /api/assistant/runs/:run_id/approval
POST /api/assistant/runs/:run_id/clarification
POST /api/assistant/runs/:run_id/messages
POST /api/assistant/runs/:run_id/stop
```

Panel 将这些端点映射到 OC App `/v1/assistant/...`；只做：

- 字段、长度、枚举和 cursor 收窄；
- 逐请求转发当前 principal credential；
- 统一 unavailable/timeout/unauthorized 错误；
- SSE 的 backpressure、断开和 no-store header。

OC App Assistant adapter 做：

- 认证和 actor 判权；
- 服务端生成 provider metadata，不信任浏览器传入的 principal/project/tool policy；
- 将 provider session/run 绑定到当前 principal 的可见范围；
- 调用 Hermes private API；
- 将 Hermes 原生事件做有界、向前兼容的协议投影。

第一阶段默认 founder-only。只有在 Hermes API 能持久保存并验证 per-principal ownership，且 OC MCP 使用
per-session scoped credential 后，才开放 partner。请求非 founder 时返回 404/403 的选择以现有安全策略为准，
但不得使用 Resident 的全局 founder token 替 partner 执行业务动作。

## 6. 事件和交互语义

第一版必须保真的事件：

- `message.delta` / `token.delta`
- `reasoning.delta` / `reasoning.available`
- `progress`
- `tool.started` / `tool.updated` / `tool.completed`
- `approval.requested` / `approval.resolved`
- `clarify.requested` / `clarify.resolved`
- `title.updated`
- `usage.updated` / `usage.final`
- `run.started` / `run.completed` / `run.failed` / `run.cancelled`

未知事件不得导致流中断；前端计数并安全忽略，Adapter 保留诊断信息。事件至少一次投递，浏览器按稳定
event id 去重并携带 cursor 重连。transport 断开不等于 run 终态。

批准选项以 Hermes 提供的闭集为准；前端不自行增加高权限选项。工具参数和结果按不可信文本展示，
Markdown 不执行 HTML。附件和语音在 Provider 有稳定引用合同前不纳入第一阶段。

## 7. OC MCP 与权限

Resident Hermes 的基础 Distribution 配置已经注册 `oc-app` MCP；这项能力要从配置存在提升为端到端保证：

1. Session 能发现 OC MCP；
2. 一次真实问题能通过 MCP 读取已授权 OC 事实；
3. 一次写动作由 OC owner Module 正常判权并产生审计；
4. MCP 不读取 OC Object DB 或绕过 Module API；
5. credential 不进入 prompt、transcript、浏览器响应或日志。

当前 `OC_COCKPIT_TOKEN` 是 Resident 进程级 credential。第一阶段 founder-only 可以沿用，但必须在 UI 和
合同中明确；开放多用户前改为短期、audience=`oc:mcp`、principal/project scoped 的 Session credential，
或增加等价的 delegated invocation seam。

## 8. 自动化边界

「助理 → 自动化」复用现有页面和接口，不创建第二套 schedule API：

- OC Schedule Module 拥有 ownership、授权、展示语义和 mutation；
- Hermes 拥有物理 job storage、clock、delivery 和 output；
- 系统级固定 job 的 canonical declaration 位于 `hermes/scheduling/system_jobs`；
- Distribution 只负责可移植安装，不拥有核心机固定 job；
- 助理对话中创建 schedule 也必须调用 OC Schedule capability，不能直接修改 cron store。

## 9. 能力与连接投影

组件分成两类显示：

### 9.1 Hermes 自有

- `hermes-agent`
- `hermes-schedule`
- `hermes-provider`
- `hermes-webui`
- Hermes native cron / Provider Home

### 9.2 共享依赖

- OC App / OC MCP
- AgentGateway
- Lark MCP 与平台 adapter
- Playwright MCP
- inference router / `cli-proxy-api`
- private connectivity / ingress
- telemetry ingest
- container runtime

投影从 Operations/Architecture ownership declaration 计算：优先 `lifecycle_owner`/`owner_ref` 属于 `hermes/`，
其次 `consumers` 包含 `resident-hermes`。共享依赖只显示关系和健康，源码及生命周期仍在原 owner 下。

## 10. 源码与资产收拢

### 10.1 应进入 `hermes/`

- Resident API 上游 patch 及 apply gate；
- Resident runtime descriptor；
- Provider-specific client、contract、probe 和 runbook；
- 系统 Hermes schedule 的 canonical declarations；
- 只服务 Resident Hermes 的配置和测试 fixture。

### 10.2 不应搬入 `hermes/`

- OC App Assistant HTTP adapter、actor authorization 和业务审计；
- Cockpit Panel/Web UI；
- Team Role/Profile/Skill declarations；
- shared MCP/gateway/router/network/observability；
- Provider Home 和备份数据。

### 10.3 历史资产处置

- `distribution/lifecycle/hermes/install_project_intent_dream.sh`：若仍有效，迁入系统 job declaration；若其
  `project-intent-manager` profile 已无发布来源，则退役，不能继续留下不可执行安装器；
- 顶层 `hermes-home/`：只读盘点后迁移唯一有效数据或隔离归档，不直接覆盖正式 Provider Home；
- 旧 AgentRun/Conversation：只借鉴事件适配与 UI，不恢复 OC conversation authority 和 process-local journal；
- `personal-assistant` 默认人格文案：与普通 Resident Session 对齐；
- Hermes README、provider contract、拓扑测试：恢复 Cockpit Action Chat 职责。

## 11. 失败、恢复与降级

| 故障 | 用户可见行为 | 禁止行为 |
|---|---|---|
| Hermes unavailable | 对话显示“助理暂不可达”，自动化和其他 Cockpit 页独立工作 | 静默转到 Omnigent 或本地假回答 |
| OC App unavailable | 对话可显示已有 Hermes 历史；需要 OC 的工具明确失败 | 绕过 OC 直接读写业务存储 |
| SSE 断开 | 使用 cursor 重连并重放 | 把断线标成 run failed |
| Panel 重启 | 浏览器凭 Hermes session/run id 恢复 | 依赖 Panel 内存 journal |
| pending approval | 恢复同一 run 的 pending 卡片 | 新建 run 丢弃 pending ownership |
| provider event drift | 忽略未知事件并记录诊断 | reducer crash 或把未知正文当可信 HTML |

## 12. 可观测性与数据最小化

记录：请求 id、principal ref、Hermes session/run opaque id、状态、延迟、事件数、错误类别、tool 名称。
不记录：prompt 全文、response 全文、tool 参数/结果、credential、文件正文。日志要能串起
Browser request → Panel → OC App → Hermes run，但不得成为第四份 transcript。

## 13. 完成定义

以下证据全部成立才算完成：

1. 一级导航只有一个「助理」，且包含对话、自动化、能力与连接；旧 URL 可迁移；
2. 「工作台」仍浏览器直连 Omnigent，且 Omnigent Session 继续能使用 OC MCP；
3. Cockpit 对话创建的是普通 Resident Hermes native Session，不存在 `oc-cockpit` profile/Agent/container；
4. 刷新、切换、重连后继续同一 Hermes Session；
5. approval、clarify、tool、usage、stop、queue/steer 的支持范围与 Provider 合同一致；
6. 真实 Resident run 通过 OC MCP 完成一次读和一次经授权写；
7. 自动化仍通过 OC Schedule facade 操作 Hermes physical scheduler；
8. 助理能力页正确区分 Hermes-owned 与 shared dependency；
9. 历史散落资产完成迁移、退役或书面保留裁定；不存在两份正式 Hermes Home；
10. 单元、契约、浏览器 E2E、Hermes patch、部署 smoke 和 Golden Journey 全部通过。

## 14. 2026-08-31 实施记录

- 一级导航已改为「今日 / 助理 / 运行中心 / 工作台 / 空间…」；`act`、`cron` 仅保留为 URL 迁移输入；
- 「助理」已组合「对话 / 自动化 / 能力与连接」，自动化继续复用原 Schedule facade；
- Cockpit 对话经 Panel 和 OC App founder-only facade 落到 `oc_cockpit_*` Hermes native Session；没有新增
  profile、Resident container、OC transcript store 或 Panel run journal；
- Provider 的交互、metadata、Session continuity 与 cursor replay 由三个 tracked upstream patch 提供，部署时
  幂等应用且 drift fail closed；
- OC App 只保存授权规则，不保存 transcript；能力页由 Operations runtime declarations 计算 owned/shared；
- 失效 `project-intent-manager` 安装器已退役，旧顶层 `hermes-home/` 只做无 secret 清单并隔离保留；
- contract Golden Journey 已覆盖三条使用方式；full-mode Resident Journey 已编码真实 Session → OC MCP →
  可回滚 Schedule 写入 → owner 验证/清理，必须在正式凭据与已部署容器环境运行后才能签署生产 Gate。
