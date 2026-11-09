# OC 双向连接的协议定位：MCP · ACP · A2A 与 Omnigent / Prefect

> ⚠️ 历史调研档：这是 2026-11-09 的事实快照与定位结论，不是现行架构权威。
> 当前接入合同以 [`../design/30-interfaces/mcp.md`](../design/30-interfaces/mcp.md) 和
> ADR [0122](../adr/0122-omnigent-runtime-plane-direct-workbench-and-managed-session-role.md) 为准。
>
> 同日后续：创始人决定彻底下掉 Omnigent，反向连接改为「领任务 + 唤醒阶梯」，见
> [`agent-wake-ladder-and-coverage-2026-11-09.md`](agent-wake-ladder-and-coverage-2026-11-09.md)。
> 本文关于协议区别、代码现状和许可的事实仍然有效；「反向经 Omnigent 落地」的路线已被该文取代。
>
> 核查基线：OC 分支 `feat/protected-release@7960a68c`；Omnigent `fc89a3ba3`（0.14.0，Alpha）；
> Prefect 3.8.3。外部事实核查于 2026-11-09，来源见文末。

## 结论

OC 的卖点是「连接」：正向让 Agent 用 OC，反向让 OC 管 Agent。两条线各自对应的业界协议如下。

| 方向 | 做什么 | 对应标准 | OC 现状 |
|---|---|---|---|
| 正向 Agent → OC | Agent 调用 OC 的能力 | **MCP** + OAuth | 已严格对齐 |
| 反向 OC → Agent | 开会话、发消息、审批、中断 | **ACP**（Agent Client Protocol） | 经 Omnigent 落地；当前启用的 Agent 走厂商 SDK，未走 ACP 线协议 |
| 对等 Agent ↔ Agent | 跨 authority 的发现与任务协作 | **A2A** | 未落地；等真实远端对等 Agent 出现再做 |

四条定位判断：

1. **反向控制对应的标准是 ACP，不是 A2A。** A2A 要求对方自己是一台发布 AgentCard 的服务端；
   Claude Code、Codex、WorkBuddy 这类桌面 Agent 不暴露 A2A 端点。
2. **Omnigent 是 ACP 的能力超集，不是协议超集。** 它覆盖 ACP 的全部会话语义并多出一层
   多机、权限与工作台，但对外是自己的私有 Session API，ACP 客户端不能直接连它。见下文对照表。
3. **A2A 目前不在代码里。** 早期只借用过 AgentCard 的字段形状，后来随重构移除。不强求。
4. **Prefect 与协议无关。** 它是工作流编排引擎，管重试、挂起、恢复。

对外可以如实说的口径：正向严格 MCP + OAuth；反向通过受管 Host 控制会话，兼容 ACP。
「严格踩在 A2A 上」目前不成立，不要这样宣传。

## 三个协议的区别

| 协议 | 谁 ↔ 谁 | 单元 | 传输 | 治理 |
|---|---|---|---|---|
| MCP | Agent（client）→ 工具/数据（server） | MCP server | stdio、Streamable HTTP | Anthropic 发起的开放协议 |
| ACP | 客户端（编辑器/宿主）→ 一个 Agent 的会话 | Session | 规范只定义 stdio；Streamable HTTP 远程传输仍在 RFD | Zed 主导，JetBrains 参与 |
| A2A | Agent ↔ Agent（对等、互不透明） | AgentCard + Task/Message/Artifact | JSON-RPC、gRPC、HTTP+JSON | 开放基金会项目，1.0 已发布 |

「ACP」有两个同名物：

- **Agent Communication Protocol**（IBM）：2025 年 8—9 月并入 A2A，仓库已归档，不再存在。
- **Agent Client Protocol**（Zed）：现在说 ACP 基本指它，ADR 0094 / 0119 里用的也是它。

三者字段级细节见 [`../reference/agent-standard-protocols.md`](../reference/agent-standard-protocols.md)
（该文覆盖 Skills / MCP / A2A，未覆盖 ACP）。

## 为什么反向控制必须随 MCP 一起装一个组件

ACP 规范目前只定义 stdio：Agent 作为客户端的本地子进程运行。OC 在云端或另一台机器上，
无法直接拉起用户机器上的 Agent。所以必须有一个驻留在用户机器上的进程，负责：

1. 在本地拉起 Agent（经 ACP、厂商 SDK 或 CLI 子进程）；
2. 主动回连 OC 侧的 Server（穿 NAT）；
3. 把会话事件上送、把控制指令下发。

这个进程就是 `oc enroll --managed` 安装的 Omnigent Host。这也解释了三档接入
（见 [`oc-agent-three-tier-adapter-architecture-2026-11-07.md`](oc-agent-three-tier-adapter-architecture-2026-11-07.md)）：

| 档位 | 反向通道 | 是否踩标准 |
|---|---|---|
| connected | 无 | 不涉及 |
| notified | 各厂商私有 webhook / OpenAPI（WorkBuddy、Grok Bot、DuMate） | 否，逐家适配 |
| managed | Omnigent Session API | 否（私有接口）；内部可承载 ACP |

## Omnigent 与 ACP 的对照

ACP v1 的方法与 Omnigent 的对应能力。Omnigent 一列的证据来自
[`omnigent-capability-matrix-8ad8c7bd7.md`](omnigent-capability-matrix-8ad8c7bd7.md)
（固定 commit `8ad8c7bd7`，早于当前 pin）和 `hands/providers/omnigent/provider.py`。

| ACP 方法 | 含义 | Omnigent 对应 |
|---|---|---|
| `initialize` / `authenticate` | 能力协商与认证 | Server 账户认证、Harness catalog 的能力描述 |
| `session/new` | 新建会话 | `POST /v1/sessions` |
| `session/load` | 恢复会话 | Get Session + Harness 的 warm/cold resume（因 Harness 而异） |
| `session/prompt` | 发送一轮用户输入 | 向 Session 提交 `message` 事件 |
| `session/cancel` | 取消当前轮 | `interrupt` 事件 |
| `session/update` | Agent 流式回报进度 | `GET /v1/sessions/{id}/stream`（SSE，快照 + 实时尾，无重放） |
| `session/request_permission` | Agent 请求人批准 | Policy 的 ALLOW / DENY / ASK 与 Workbench 审批 |
| `elicitation/create` | Agent 向人要补充输入 | Harness 的 elicitation（JSON-RPC 或 hook） |
| `fs/*`、`terminal/*` | Agent 借客户端读写文件、跑终端 | 有文件、diff、终端资源接口，但**方向不同**：是给人查看现场，不是 Agent 借用客户端能力 |

Omnigent 在 ACP 之外多出的部分：Host 清单与在线状态、NAT 回连隧道、多机调度、
会话 ACL 与分享、fork / archive / delete、sandbox 与 git worktree、用量统计、统一 Workbench。

所以「超集」这个说法要带限定：

- **能力上是超集。** ACP 能表达的会话动作，Omnigent 都有对应物，并多一层运行平面。
- **协议上不是超集。** Omnigent 对外不讲 ACP 的 JSON-RPC；只在内部把 ACP 当作一种
  Harness 接入方式（`integration_mode=acp-subprocess`）。
- **`fs/*`、`terminal/*` 语义不等价**，不能算作直接覆盖。

## 代码现状（2026-11-09 核实）

**ACP 当前未实际启用。**

- `hands/providers/omnigent/operations/agents/` 下 5 个 Agent 的 Harness 是
  `claude-sdk`（claude-sdk、claude-vscode）、`copilot`（copilot、copilot-vscode）、`pi`（pi-hy3）。
- OC 维护的 15 个补丁改的是 `claude_sdk_executor.py`、`copilot_executor.py` 等，即厂商 SDK 路径。
- `pi` Harness 内部是否经 ACP 未核实（仓库未检出 Omnigent 源码）。
- 代码里唯一的 ACP 痕迹是 `distribution/client/agent_runtime.py` 把 `acp-subprocess`
  识别为一种无需终端的接入模式。
- ADR 0094 / 0119 的「ACP-only driver」在接入 Omnigent（提交 `58874483`）时已退役。

**A2A 当前不在代码里。**

- 排除文档后，全仓搜不到 `A2A` 或 `AgentCard`。
- 历史上只有提交 `3f6c3bf5` 把 roster descriptor 对齐过 `AgentCard.description`，属于借用字段形状，
  从未有 A2A 线上通信。该对齐在迁往 Contexture OC App 时（`7c0cbaeb`、`120699b1`）移除。
- Team 模块现在使用自己的 `ProfileDescriptor` / `HandDescriptor`。

## 向统一协议靠拢的路线

各家工具会逐步向统一协议收敛。OC 的做法是让私有部分留在适配层，标准成熟一块就换一块，
不提前为「对齐标准」预建东西。

| 触发条件 | 动作 |
|---|---|
| 接入只讲 ACP 的 Agent（如 Gemini CLI、Grok Build） | 启用 Omnigent 的 ACP Harness，补 Hand gate 验证；这是 ACP 第一次真正上线 |
| ACP 的 Streamable HTTP 远程传输定稿 | 评估能否让部分 Agent 免装 Host 直接受管；重新审视 managed 档的安装成本 |
| 某 notified 档厂商开放 ACP 或等价会话接口 | 按三档文档 P3，评估升级为 Session Adapter；不改三档定义 |
| 出现真实的远端对等 Agent authority | 落地 A2A：pin 官方 proto / SDK，生成类型并过 conformance；在此之前不建本地 Task Store |
| 需要让外部 Agent 把 OC 受管 Agent 当对等方调用 | OC 对外暴露 A2A 服务端，把受管 Agent 投影为 AgentCard；这是新增的对外接口，不替代控制机制 |

两条不变的边界：

- MCP 不是 A2A 的替代绑定；Team 内部同一 authority 下的协作不套 A2A
  （[`agent-coordination-landscape-2026-08.md`](agent-coordination-landscape-2026-08.md) §6 已裁定这是范畴错误）。
- 待人项的状态词汇沿用 ACP 形状，卡状态词汇借自 A2A；两套各管一段，不要混用。

## 许可与商用风险

Prefect 与 Omnigent 均为 Apache-2.0，允许商用、修改、闭源再分发。版权风险低。

| 项 | 状态 |
|---|---|
| Prefect 许可 | Apache-2.0（主仓 `LICENSE`，Copyright Prefect Technologies, Inc.） |
| Omnigent 许可 | Apache-2.0，仓库含 `LICENSE` 与 `NOTICE`；`source.lock.yaml` 同记 |
| 安装包内的声明 | 已带 `THIRD-PARTY-NOTICES.txt`；各包 `dist-info/licenses` 下有 LICENSE / NOTICE |

待办与需要留意的点：

1. **修改声明未核实。** OC 分发的是打了 15 个补丁的 Omnigent。Apache-2.0 第 4(b) 条要求
   改过的文件带修改声明，需检查 wheel 内是否满足。
2. **商标。** 不能把 Prefect、Omnigent、Databricks 的名称或标识用作 OC 的产品品牌；
   「基于某某构建」这类来源说明可以。
3. **上游变更。** 未来版本可能改许可，已发布版本不受影响。Omnigent 是 Alpha、单一厂商，
   补丁维护成本比版权更现实。
4. **传递依赖未逐个审计。** core 环境约 128 个包。Omnigent 环境含 `claude-agent-sdk`；
   被控的 Claude Code、Codex、Copilot 各有服务条款，属于条款合规而非版权问题。
5. **Prefect 的去留是工程问题。** core 锁文件中约 81 个包只为它存在，另需一个常驻
   `prefect-server` 进程；是否保留应作为独立任务评估，与许可无关。

以上不是法律意见。正式商用前应做一次全量许可扫描并请律师复核。

## 来源

- [ACP protocol overview](https://agentclientprotocol.com/protocol/overview)
- [ACP transports](https://agentclientprotocol.com/protocol/transports)
- [A2A specification](https://a2a-protocol.org/latest/specification/)
- [omnigent-ai/omnigent](https://github.com/omnigent-ai/omnigent)
- [PrefectHQ/prefect LICENSE](https://raw.githubusercontent.com/PrefectHQ/prefect/main/LICENSE)
- [Agent communication protocols: A2A, ACP, and MCP](https://crystl.dev/blog/agent-communication-protocols/)
- [ACP — Agent Communication Protocol research](https://rywalker.com/research/acp-agent-communication-protocol)
