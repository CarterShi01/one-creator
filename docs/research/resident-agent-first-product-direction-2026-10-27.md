> ⚠️ 历史调研档（2026-11-05 更新边界）：下文保留 2026-10-27 的研究原文，其中“等待 Muse 后再迁移”、Hermes 内置入口和退休条件不是当前执行计划。当前先完成阶段一产品部署隔离、验证并推送 master，再进行阶段二：全部 Hermes 专用代码及资产集中到根目录 hermes/（独立 UI 当前仍在 Cockpit，尚待迁移）。Hermes 独立 mock 继续承接日常工作，不因分离下线，也不限于测试；五个普通身份通过公开 OC MCP 接入。未来可以替换或多 Agent 并存，不强迁私人记忆或删除已有日程。操作以 [Hermes 独立 mock 部署手册](../runbooks/hermes-mock-deployment.md) 和 [现行集成边界](../design/40-runtime/integrations.md) 为准；离线验证不代表已经推送或部署。

# 常驻 Agent 优先的 OC 产品方向备忘录

- **记录日期：** 2026-10-27
- **状态：** 方向共识，等待真实 Muse 接入验证
- **当前动作：** 只记录，不实施
- **未来触发条件：** Muse 个人 Agent 能以正式 Connector/MCP 方式稳定使用 OC，并完成真实日常闭环

## 1. 一句话结论

OC 不再以“自带常驻助理和聊天软件”为长期方向。未来以 Muse、Grok Bot 等供应商提供的常驻 Agent 为用户日常入口；OC 作为可插拔的共享工作大脑，为这些 Agent 提供项目、团队、任务、文档、执行和审计能力，并继续通过 Omnigent 接入 Claude Code、Codex 等 Code Agent。

```text
用户
  │ 日常聊天、语音、主动提醒、定时工作
  ▼
Muse / Grok Bot / 其他常驻 Agent
  │ OC Connector / MCP
  ▼
OC：共享工作大脑
  ├─ Project / Team / Task / DAG
  ├─ Document / Context / Artifact
  ├─ Permission / Approval / Audit
  └─ Code Agent delegation
          │
          ▼
       Omnigent
        ├─ Claude Code
        ├─ Codex
        ├─ Muse Code
        └─ Grok Build
```

## 2. 这不是从零转向

Hermes Resident Agent 当前已经验证了基本模式：Hermes 独立常驻并提供交互，OC 通过 MCP 提供权威业务能力。未来的变化不是再造这条链路，而是把 Hermes 特例转成供应商无关的接入方式。

现有 OC MCP 已经是 Agent 操作 OC 的合同。项目、任务、团队、文档等读写不需要再设计一套新的 Agent Contract，也不需要为 Muse、Grok Bot 分别复制业务服务。

未来所谓 Adapter 应当非常薄，只负责：

1. 安装或连接方式；
2. OAuth、身份映射和供应商要求的 Manifest；
3. 连接健康与能力声明/探测；
4. 必要的供应商格式转换。

所有业务操作继续进入同一套 OC MCP。

## 3. 产品交互重心

用户日常关注重心应在 Muse、Grok Bot 等常驻 Agent，而不是 OC 的消息和聊天。

```text
用户和 Agent 对话；
Agent 在 OC 办事；
用户进入 OC 查看事实、做决策、处理例外。
```

| 用户行为 | 长期主要入口 |
|---|---|
| 日常聊天、语音、临时交代 | 常驻 Agent |
| 主动提醒、定时汇报、跨应用办事 | 常驻 Agent |
| 项目、任务、团队、文档全局状态 | OC |
| Code Agent 执行进度与成果 | OC |
| 审批、阻塞、失败、风险 | OC；常驻 Agent 可提醒并深链进入 |
| 权限、接入、审计 | OC |

OC Web 与 Mobile 长期定位为控制室和事实查看器，不再与供应商常驻 Agent 竞争完整聊天体验。

## 4. 消息与聊天的长期处理

当外部常驻 Agent 真实接入并达到替代条件后：

- “聊天”从一级入口退出；OC 不再维护自己的通用常驻聊天体验。
- “消息”从聊天式收件箱收敛为“待处理”：审批、阻塞、失败、重要变更和需要确认的事项。
- OC 可以保留底层事件、回执、评论、审批和审计，但不需要把它们包装成另一套 IM。
- 没有连接常驻 Agent 的用户是否仍保留降级入口，应在迁移时单独决定，不能在本备忘录阶段预删。

不要同步不同供应商的完整聊天记录。供应商保存对话与个人记忆；OC 保存明确、可共享、可审计的工作事实。

## 5. 多个常驻 Agent

同一个 OC 可以同时被多个常驻 Agent 使用，例如个人 Muse、个人 Grok Bot、公司 Team Bot 和过渡期 Hermes。它们共享 OC 中的项目、任务、文档和交付物，但各自保留自己的聊天、记忆、Routine 和云电脑。

OC 的价值不是成为这些 Agent 的统一聊天客户端，而是成为它们共同依赖、可跨供应商延续的工作事实系统。

## 6. 三条平面保持分离

```text
一、常驻 Agent 接入平面
Muse / Grok Bot / Hermes → OC MCP → OC 业务能力

二、Team Tool 平面
Team 中的 Agent → agentgateway → Team Tools

三、Code Agent 执行平面
OC → Omnigent → Claude Code / Codex / 其他 Code Agent
```

### agentgateway 不可替代

agentgateway 继续作为 Team Tool 的统一入口，负责工具路由、鉴权、安全和可观测性。它与常驻 Agent Connector 是不同边界，本轮及后续 Muse 验证阶段都不应为了“统一抽象”而合并或替换它。

- Agent Connector 解决“谁在使用 OC”。
- agentgateway 解决“Team 的工具从哪里统一进入”。
- Omnigent 解决“OC 可直接控制的 Code Agent 在哪里执行”。

## 7. 关于直接控制 Muse/Grok Bot 的研究结论

### 7.1 MSP/ACP 不能控制个人常驻 Agent

- Muse Session Protocol 驱动的是本地 `muse serve` / Muse Code Session，不是 Muse Personal Agent 的主聊天或 Muse Secure VM。
- ACP 对 Grok 的支持指 Grok Build，不是 Grok Bot。
- Omnigent、Happy Agent、ACP/MSP 无法越过供应商产品边界，接管现有 Muse/Grok Bot 主聊天或云电脑。

因此，不为“控制 Muse Personal Agent”建设 MSP Adapter；那只会增加一种 Code Agent。

### 7.2 供应商未来可能开放什么

研究判断：任务级 API、状态、事件、审批和企业管理接口很可能继续开放；原始 VM、凭据、浏览器 Cookie、Host Root 或完整内部客户端协议大概率长期不开放。

Meta 已公开宣布未来企业平台包含 Muse API；Grok Bot 已出现企业 Admin API、VM 生命周期管理、审计、策略和 Connector 能力，但目前仍没有面向主聊天的通用任务控制 API。

OC 不再等待供应商开放整机控制。未来若出现正式 Task API/A2A，只作为增强接入，不作为当前产品成立的前提。

## 8. 不采用的折中方案

本轮不采用“OC 写任务邮箱，常驻 Agent 定时轮询 MCP”作为正式产品路径。它存在唤醒延迟、弱取消、弱状态保证和供应商行为依赖，产品效果不足。

Computer Use 可以作为低频兜底，但不能成为常规业务链路。稳定路径应当是 Muse/Grok Bot 通过正式 OC Connector/MCP 调用 OC；网页自动化只处理尚未被工具覆盖的长尾操作。

## 9. 能力扫描：真正尚未完成的抽象

OC MCP 已经存在。下一项值得设计的公共机制是：识别当前接入了哪些常驻 Agent，以及它们实际给系统带来了哪些能力。

### 9.1 Hermes 当前需要归一化的能力

| Hermes 实例 | 当前承载 | 归一化能力建议 |
|---|---|---|
| Conversation Hermes | 对话、Session、流式运行、批准、澄清、停止/转向 | `resident.conversation` |
| Cron Hermes | 定时触发、后台执行、结果记录与投递 | `resident.scheduling`、`resident.background_work` |
| Information Hermes | 入站信息理解、丰富、分拣和回复决策 | `resident.information_processing` |
| Notebook Hermes | 通过 OC MCP 进行交互式笔记管理 | `resident.notebook_assistance` |
| Team Hermes | Team 能力建设、发现、学习任务协作 | `resident.team_collaboration` |

以下不属于 Hermes 能力：OC 项目/任务/团队/文档本身、消息 Authority、Notebook 数据 Authority、Omnigent 执行能力、agentgateway Team Tools、浏览器语音与通知。

### 9.2 扫描不读取产品说明书

运行时扫描依赖机器证据：

1. 部署/安装 Manifest 声明安装了什么；
2. Provider identity/capabilities 接口确认当前是谁；
3. health/readiness 确认现在是否可用；
4. tool-plane 状态确认 OC MCP 是否真正连通；
5. 聚合器生成带 `observed_at` 的能力快照。

Hermes 已经具备大部分信号：

- Conversation：`GET /v1/capabilities`
- Cron：`GET /cron/identity`、`GET /health/ready`
- Information：`GET /information/identity`
- Notebook：`GET /notebook/identity`
- Team：`GET /team/identity`
- 各实例已有 `runtime.yaml`、health 和 tool-plane 信息

因此未来只需增加一个很薄的 `HermesCapabilityProbe` 和聚合读取接口，不需要重新设计 Hermes 业务 API。

建议状态：`declared`、`ready`、`degraded`、`unavailable`、`stale`。扫描可在启动、配置变化、定时刷新和人工刷新时执行；前端读取缓存快照，不在每次页面渲染时读取说明书或直接探测所有 Provider。

对 Muse/Grok Bot 等封闭云产品：Adapter Manifest 提供声明能力，OAuth/Connector 调用和可用的官方 API 提供运行证据。无法实时验证的能力只显示 `declared`，不能伪装成 `ready`。

## 10. 前端未来组织方式

系统页面最终按能力来源分为三个独立区域：

```text
常驻 Agent
  Muse / Grok Bot / Hermes
  对话、后台工作、定时、信息处理、Computer Use 等

Code Agent
  Omnigent 提供的 Claude Code、Codex、Muse Code、Grok Build 等

Team Tools
  agentgateway 提供的统一工具目录与健康状态
```

当前页面中写死的 `Resident Hermes`、`Cron Hermes`、`Information Hermes`、`Notebook Hermes` 应在未来改为功能名称，Provider 作为动态来源展示。页面是否保留由产品迁移阶段决定，不在今天修改。

## 11. Muse 接入后的迁移顺序

只有满足以下条件才开始改造：

1. Muse Connector 能稳定读取和写入 OC 核心业务；
2. 项目、任务、团队、文档和 Code Agent 委托形成真实闭环；
3. Muse 的后台运行、定时、通知与 Computer Use 达到可接受体验；
4. 身份、权限、审批和审计边界得到验证；
5. 经过一段真实日常使用，而不只是演示成功；
6. 已有回滚方式，Hermes 在迁移期仍可恢复。

满足后按以下顺序逐步实施：

1. 建立最小常驻 Agent 能力快照和 Hermes Probe；
2. 接入 Muse 并使用相同能力展示；
3. 将 OC 前端的 Hermes 名称和假设改成动态 Provider；
4. 把用户日常入口迁移到 Muse；
5. 将 OC 消息收敛成待处理/审批/异常；
6. 从一级导航移除聊天；
7. 分批退休 Conversation、Cron、Information、Notebook、Team Hermes 中已被证明替代的部分；
8. 最后移除 Hermes 构建、部署、客户端、Provider Adapter 和专用前端代码。

### 保留与删除必须按 Authority 区分

未来可以删除的是 Hermes 执行实现和重复交互面，不是 OC 的业务 Authority：

- 删除 Notebook Hermes，不删除 OC Notebook 数据与文档能力。
- 删除 Information Hermes，不删除 OC Information 事件与审计。
- 删除 Cron Hermes 前，先确认 Schedule 是否完全交由外部常驻 Agent；不能误删仍被其他自动化依赖的确定性调度。
- 删除聊天页面，不代表删除任务评论、审批、执行事件和审计记录。
- 删除消息一级入口，不代表删除 OC 内部事件和“待处理”投影。

## 12. 今天明确不做的事情

- 不修改前端导航。
- 不删除消息、聊天、自动化或 Hermes 代码。
- 不实现 Muse/Grok Bot Adapter。
- 不实现 MSP-to-Muse Personal Agent。
- 不增加 A2A 基础设施。
- 不修改或合并 agentgateway。
- 不重做 OC MCP。
- 不把本备忘录提升为现行设计。

## 13. 最终产品定位

```text
常驻 Agent：理解用户、沟通、主动工作、使用云电脑
OC：理解组织、保存事实、协调工作、连接专业执行者
Omnigent：运行和控制 Code Agent
agentgateway：统一提供 Team Tools
```

对用户而言，OC 是可以插入任意常驻 Agent 的共享大脑；对常驻 Agent 而言，OC 是稳定、可读写、可审计的工作系统；对 OC 而言，Hermes、Muse、Grok Bot 都只是可替换的外部使用者，不再是产品本体。

## 14. 研究参考

- Meta Muse 产品与 Secure VM：<https://about.fb.com/news/2026/09/introducing-muse-personal-ai-agent/>
- Muse 安全架构：<https://research.meta.ai/blog/security-and-safety-for-ai-agents-our-approach-with-muse>
- Muse Connector 指南：<https://platform.muse.ai/docs>
- Meta Enterprise Platform / Muse API 方向：<https://about.fb.com/news/2026/09/launching-meta-enterprise-platform/>
- Grok Bot：<https://docs.x.ai/grok-bot/overview>
- Grok Bot Team Bots：<https://docs.x.ai/grok-bot/team-bots>
- Grok Custom MCP Connector：<https://docs.x.ai/grok/connectors>
- Grok Bot 企业管理：<https://docs.x.ai/grok-bot/teams-and-enterprises>
- Grok Bot 云电脑管理：<https://docs.x.ai/grok-bot/computers>
- Muse Code MSP（只覆盖 Muse Code）：<https://meta-models.github.io/muse-code-sdk/next/guides/msp-concepts/>
- A2A Task 生命周期：<https://a2aproject.github.io/A2A/latest/topics/life-of-a-task/>
