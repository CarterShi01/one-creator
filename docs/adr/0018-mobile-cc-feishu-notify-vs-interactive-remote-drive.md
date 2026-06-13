---
id: "0018"
title: "移动端操作 CC:飞书做免费通知+审批,交互式远程做编码驱动"
status: accepted
date: 2026-06-13
deciders: [founder, architect]
consulted: []
informed: []
tags: [mobile, claude-code, feishu, lark-mcp, billing, june-15, remote-control]
project: "one-creator"
# ── AgDR provenance ──
agent: "claude-code"
model: "claude-opus-4-8"
session: "founder ad-hoc research session 2026-06-13"
trigger: "创始人:人离不开 PC,想在手机上和 CC 交互,调研业界方案"
# ── 图的边 / 演化 ──
supersedes: null
superseded_by: null
depends_on: []
related_to: ["0009"]
kanban: ""
---

# 0018. 移动端操作 CC:飞书做免费通知+审批,交互式远程做编码驱动

> **Y-statement**:在「创始人离不开 PC、想手机上交互 CC」的诉求下,面对「中国 GFW」与「Anthropic 6-15 计量新政」两条互相拉扯的约束,我们决定**按功能拆通道**——**飞书(经已接的 Lark MCP)只做通知+审批**(用 IM API、不耗 CC token,免费/不过墙/不触发 6-15),**实际编码驱动交给交互式远程**(Happy / 官方 Remote Control `/rc`,PTY 交互式=订阅计费、6-15 安全),放弃「用飞书聊天桥直接驱动 CC」这一看似顺手实则吃计量池的方案,以达成**零额外计费 + 零翻墙摩擦 + 契合脑-手架构**,接受**手机深度编码体验略弱、需 iPhone/Tailscale 兜底交互式远程**。

## Context and Problem Statement

创始人当前必须坐在 PC 前与 CC 交互,人离开即停摆,效率受限。诉求:**手机上也能和 CC 交互**。约束有三:
1. **人在中国**,CC 跑在**新加坡 Ubuntu 节点**,手机在墙内 —— 任何跨境实时长连接都受 GFW 限速/掐断。
2. **Anthropic 6-15(2026-06-15)计量新政**:把 **Agent SDK / `claude -p` / GitHub Actions / 第三方 Agent 应用**从订阅池迁进**独立计量信用池**(Pro $20 / Max $100–200,按 API 费率,用尽即停或溢出计费)。创始人**明确要求避免**手机操作落入 API 流量池计费。
3. **被烧史**:订阅 OAuth 令牌被当自动化 API 后端用过,导致账号被封(见 hermes-home 记忆 oauth-haiku-shim-caused-account-ban);此账号=脑的生命线,经不起再封。

问题:在这三条约束下,**手机操作 CC 的正确通道形态是什么**?

## 调研过程(决策的事实地基)

### 1) 业界方案普查(两大类)
- **A 类「手机=本地交互会话的一扇窗」**:会话仍在你机器跑,手机远程操控。
  - 官方 **Remote Control**(2026-02-25 发布,`claude` 2.1.52+,会话内 `/rc`):第一方流式连接,无需端口转发/VPN,断网自动重连。Max 优先 preview。
  - **Happy Coder**([slopus/happy](https://github.com/slopus/happy),MIT,⭐21.8k/fork 1.8k,活跃):`happy` CLI 包住**已登录的交互式 `claude`**,relay + E2E 加密转发到 iOS/Android/Web;推送 + 语音输入;server 开源可自托管。
  - **Omnara**($9/月,闭源同类)。
- **B 类「会话跑云端沙箱」**:claude.ai/code + 官方 iOS/Android App,PC 可关机;但 relay 在境外、墙内可达性不稳。
- **DIY**:SSH + tmux + 手机终端(Termius/Blink);claudecodeui/CloudCLI 自托管 WebUI。

### 2) 关键技术裁决:**计费由「CC 怎么被调用」决定,不由「谁在看会话」决定**
- **交互式 TUI(PTY)** → **订阅池**(和你坐在键盘前一样)→ **6-15 安全**。
- **`claude -p` / Agent SDK(headless,结构化 `stream-json`)** → **6-15 计量池**(GitHub issue anthropics/claude-code#43333 已实证:`claude -p` 走 OAuth 也按 API 计费)。

裁决 Happy:源码依赖 **node-pty**、要求 `claude` 已登录、透传参数给交互式 `claude`(`access.key` 是 Happy 自己的 relay/E2E 凭证,非 Anthropic API key)→ **Happy = 交互式 = 订阅计费,本身不碰 Anthropic API,物理上无法把用量挪进计量池**。唯一意外计费坑:运行环境若存在 `ANTHROPIC_API_KEY`,`claude` 会优先按 API 计费(与工具无关,须确保该环境变量不存在)。

### 3) 飞书路线普查 + 源码裁决(反直觉结论)
飞书是国产 App,墙内原生丝滑、新加坡节点出站连飞书网关可达(Lark MCP 已验证),**整条链不跨 GFW**——一度被判为中国场景最优。开源生态成熟:

| 项目 | ⭐ | Fork | 最近 push | 调 CC 方式 | 6-15 计量? |
|---|---|---|---|---|---|
| [op7418/Claude-to-IM-skill](https://github.com/op7418/Claude-to-IM-skill) | 2706 | 310 | 2026-03 | **Agent SDK `query()`** | **是** |
| [zarazhangrui/lark-coding-agent-bridge](https://github.com/zarazhangrui/lark-coding-agent-bridge)(原 feishu-claude-code-bridge) | 1161 | 172 | 2026-06(活跃) | **`claude -p --output-format stream-json`** | **是** |
| joewongjc/feishu-claude-code | 152 | 34 | 2026-04 | WebSocket 桥 | 大概率是 |
| Blackman99/agent-feishu-channel | 86 | 5 | 2026-05 | CC+Codex | 大概率是 |
| shareAI-lab/lark-channel | 30 | 7 | 2026-04 | 流式卡片 | 大概率是 |
| [larksuite/cli(官方)](https://github.com/larksuite/cli) | 14013 | 958 | 活跃 | **非聊天桥**=让 AI 操作飞书(同 Lark MCP) | 不适用 |

**源码实证**(clone 后读):
- op7418 自述 `src/llm-provider.ts` = Claude **Agent SDK `query()` → SSE**。
- zarazhangrui `src/agent/claude/adapter.ts` L61–64 启动命令 = `claude -p --output-format stream-json --verbose --permission-mode … [--resume …]`,用 `cross-spawn` 而非 node-pty。

**两个领头项目均落计量池**,且这是**近乎宿命**:飞书桥的卖点是**流式卡片**(文字+工具调用实时刷新),渲染卡片**必须**拿结构化 `stream-json`,而 `stream-json` **只有 headless(`-p`/SDK)才产出**(交互式 TUI 只吐 ANSI 乱码)。**「飞书卡片体验」⟹ headless ⟹ 6-15 计量池,因果绑死。**

### 4) 两条路风险正好相反(决策枢纽)
| | 渲染 | 调 CC | 计费 | 6-15 | 其它风险 |
|---|---|---|---|---|---|
| **Happy / 官方 `/rc`** | 终端 | **交互式 PTY** | **订阅池** | **不触发** | GFW 摩擦 + Feb ToS 灰区(但不抽 token,封号风险远低于 OpenClaw 类) |
| **飞书聊天桥** | 卡片 | **`claude -p`/SDK** | **计量池** | **触发** | 无 GFW、契合脑架构,但烧计量信用 |

→ **创始人最担心的「手机操作走 API 流量池计费」,在飞书聊天桥上是真的、且躲不掉;反而 Happy/`/rc` 安全。** 这把「中国就该用飞书」的直觉推翻。

## Decision Drivers
- **6-15 计量池必须避开**(创始人硬约束,且有被封史,对计费/风险高度敏感)。
- **中国手机零翻墙摩擦**(新加坡 relay 跨境长连接不可靠;飞书墙内原生)。
- **复利 / 契合架构**:复用已接的 Lark MCP([[lark-mcp-hand-wired]]),贴 Hermes-中心(脑是唯一看板写者/嘴,手是异步 subagent,见 ADR 0009)。
- **glue-only**:不自造,缝已有开源件。

## Considered Options
| 选项 | 优点 | 缺点 | 风险 |
|---|---|---|---|
| **A(选中)按功能拆:飞书=通知+审批 / 交互式远程=驱动** | 通知/审批走 Feishu IM API 不耗 CC token=免费/不过墙/不触发 6-15;驱动走交互式=订阅安全;复用 Lark MCP+契合架构 | 手机深度编码体验略弱;驱动侧仍需 iPhone(安卓 FCM 被墙)/Tailscale 兜底 | 低 |
| B 纯飞书聊天桥直接驱动 CC | 卡片体验好、无 GFW、单通道 | **每条消息吃 6-15 计量信用**;且绕过脑=与 Hermes-中心架构打架(平行 CC 路径) | 中(持续计量计费 + 架构债) |
| C 纯 Happy/官方 `/rc` | 订阅安全、深度编码强 | 中国手机 relay 跨境抖,需 Tailscale+iPhone;Feb ToS 灰区;不沉淀进脑架构 | 中(可用性 + 灰区) |
| D 云端沙箱(claude.ai/code) | PC 可关机 | relay 境外墙内不稳;独立沙箱不接本地新加坡环境 | 中 |

## Decision Outcome
**选 A:按功能拆通道。**
- **通知 + 审批 → 飞书(经 Lark MCP,已接):** 脑往飞书推「CC 要审批 / 任务完成 / 报错」,人在飞书回。**用的是飞书 IM API,不是 CC 的 token —— 既不吃 6-15 计量,也不过墙,零成本。** 这是飞书在本架构里真正零风险的用法。
- **实际编码驱动 → 交互式远程(Happy 或官方 `/rc`):** PTY 交互式=订阅计费=6-15 安全。Happy 为开源主选,官方 `/rc`(Max 已具备)为零歧义平替。
- **明确弃用**:`claude -p` 系的飞书聊天桥当主力驱动(选项 B)——否则手机每条消息都在烧 6-15 计量信用,正是要避开的。zarazhangrui/lark-coding-agent-bridge 架构最干净、最活跃,**仅**在愿为卡片体验付计量费、且懒得碰 Tailscale 时作为可选。

## Consequences
- **好**:计费零意外(驱动留订阅池);中国手机零翻墙;复用 Lark MCP=复利;贴 Hermes-中心架构。
- **坏 / 代价**:两个通道而非一个;交互式驱动侧需 iPhone(安卓 FCM 墙内不可达)+ 可能 Tailscale;手机深度编码不如桌面。
- **后续动作**:
  1. 落地飞书通知+审批:脑/看板事件 → Lark MCP 推卡片(审批走行内按钮),回链看板卡。
  2. 验证交互式远程:确认 `claude` 版本可开 `/rc`;或在新加坡节点起 Happy(自托管 relay 挂 tailnet,iPhone 进 tailnet),并**核查拉起 `claude` 的环境无 `ANTHROPIC_API_KEY`**(防计费坑)。
  3. 守住不变式:任何「手机驱动 CC」若走 headless,即视为吃计量池,需显式预算审批(关联 6-15 成本治理)。

## Links
- Kanban: —(创始人即席调研会话,无卡)
- 相关 ADR: 0009(Hermes-中心编排、外部手=异步 subagent)
- 脑侧记忆:lark-mcp-hand-wired、oauth-haiku-shim-caused-account-ban、router-config-path-and-oauth-disabled
- 来源:Anthropic 6-15 计量新政(techtimes/codersera)、Feb OAuth 第三方禁令(alternativeto/winbuzzer)、官方 Remote Control(venturebeat)、[slopus/happy](https://github.com/slopus/happy)、[zarazhangrui/lark-coding-agent-bridge](https://github.com/zarazhangrui/lark-coding-agent-bridge) `src/agent/claude/adapter.ts`、[op7418/Claude-to-IM-skill](https://github.com/op7418/Claude-to-IM-skill)、anthropics/claude-code#43333
