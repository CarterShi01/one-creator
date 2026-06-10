---
id: "0013"
title: "subagent = CC 上 per-卡收窄单元(工具按 owns 最小授权,含内置工具)+ 日常操作路径(flat Max:driver CC + /work + role-subagent + hook 回写;并行用 in-session/Agent-Teams,避开 tmux+headless=③)"
status: accepted
date: 2026-06-11
deciders: [founder, architect]
consulted: [dev, security]
informed: [qa, pm]
tags: [architecture, subagent, capability, least-privilege, cost, claude-code, operations, parallelism, brain-mcp]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-11 subagent 收窄 + 日常操作路径调研"
trigger: "用 CC/Codex(flat Max)而非 Hermes① 当 worker 省成本;需 per-卡干净收窄 + 简化日常操作 + 并行"
supersedes: null
superseded_by: null
depends_on: ["0009", "0011", "0012"]
related_to: ["0002", "0007"]
kanban: ""
---

# 0013. subagent = CC 上 per-卡收窄单元 + 日常操作路径

> **Y-statement**:在"创始人要用 **CC/Codex 在 flat Max(②)上当 worker 省成本**(不要 Hermes ① worker、不要 headless ③),
> 又要 per-卡干净收窄(ADR 0011)"的背景下,经两轮 CC 官方文档调研,我们决定:**(A) 用 Claude Code **subagent**
> 作为『per-卡收窄单元』**——每张卡起一个 role-scoped subagent(隔离 context + `tools/skills/mcpServers` 白名单),
> 做完**自动 teardown**(MCP 断、skill 不回灌),全在**一个 flat-Max 会话内、不开新进程、不碰 ③**;**(B) 纠正 ADR 0011 §#1**:
> subagent 的 `tools:` 白名单**含内置工具**(Bash/Edit/Grep…),故 **#1 能力收窄在 subagent 上是真能 enforce 的**(只读角色可硬锁
> Read/Grep/Glob、无 Bash/Edit);**工具按角色 `owns/does_not`(ADR 0012)最小授权,projector 从 roster 生成
> `.claude/agents/<role>.md`**;**(C) 日常操作路径**:一个交互式 CC = driver,`/work` slash 拉 `my_work` → 按卡 assignee
> spawn role-subagent → hook 自动回写 board;**并行用 in-session subagents(≤3)或 Agent Teams(实验),都在 ② flat;
> 避开 tmux+`claude -p` headless(=③ 计量,违成本目标)**。放弃"给 subagent 全工具(=吞并复活)""tmux+headless 当廉价并行"
> (那是 ③);以达成 flat-Max 省钱 + per-卡真收窄 + 操作简化,接受"in-session 并行 ~3 上限、Agent Teams 实验、写角色仍有语义残留"。

## Context and Problem Statement

绕这一大圈的根诉求:**用 CC/Codex(flat Max ②)跑卡,省掉 Hermes ① worker 的成本**,同时要 ADR 0011 的 per-卡收窄。
两个调研结论改变了局面:

1. **CC 主会话无法"动态卸载"已装 skill/MCP**(skill 进 context 常驻;MCP 启动时连、无 runtime 拆)。→ "一个长会话里动态换装+清理"做不到 → 否则能力只增不减 = 慢性吞并。
2. **但 subagent 解决它**:每个 subagent 隔离 context + `tools/skills/mcpServers` 白名单,**完成自动 teardown**;`tools:` 是
   **含内置工具**的白名单(doc 原句:`tools: Read,Grep,Glob,Bash` → "The subagent **can't edit files, write files, or use any MCP tools**";omit → "Inherits all tools")。→ **per-卡干净收窄,在一个 flat-Max 会话内、零新进程、零 ③。**

这同时**纠正 ADR 0011 §#1** 的旧判断("能力收窄收不掉核心 Bash/Edit、只是辅助")——那对**主会话**成立,对 **subagent 不成立**。

## Decision Outcome

### 一、subagent = per-卡收窄单元(把 ADR 0011 四道收窄在 flat Max 上给齐)

| 收窄(ADR 0011) | subagent 怎么给 |
|---|---|
| **#1 能力** | `tools/skills/mcpServers` 白名单——**含内置工具**,只读角色可硬锁(Read/Grep/Glob,无 Bash/Edit) |
| **#2 失明** | 隔离 context:看不到父会话历史/别的卡 |
| **#3 不写结构** | 不在白名单就没有建卡/路由工具 |
| **#4 一卡作用域** | 一个 subagent = 一张卡;完成即拆 |
| **清理** | 完成 **自动 teardown**(MCP 断开、skill 不回灌、verbose 不污染父会话) |

= Hermes「一卡一进程、profile 收窄、即生即弃」的干净 worker,**用 CC subagent 在 flat Max ② 上复刻,不花 ① 不花 ③**。

### 二、工具按角色 owns 最小授权(业界=被失败教育出的标准,非偏好)
- **默认收紧,按需放开**(非对称论据:over-permission 有真实事故——继承全工具的 agent 自跑 `git reset` 抹掉 40 分钟工作;over-restrict **无损害报告**,只是做不了、加回一工具即可,廉价可逆 → **存疑就收紧**)。
- **只读/判断角色硬锁**(architect 出设计 / qa 审 / code-reviewer / security / researcher / pm)→ `Read,Grep,Glob`(+`Bash` 仅跑测试/扫描)→ **机制上不可能 overreach**。
- **写角色最小写集**(dev/frontend/devops/mongolist/data)→ `Read,Edit,Write,Bash,Grep,Glob`(去掉它 `does_not` 的)→ 仍有语义残留,但 #2 隔离 context 兜"看不到别的卡"。
- **来源 = ADR 0012**:role 的 `owns/does_not` **直接派生** subagent 的 `tools:` 白名单。**team 声明 = 工具授权。**

### 三、projector 物化(ADR 0007 ③层,新增 CC subagent 目标)
`team/scripts/project.sh cc` **增产 `.claude/agents/<role>.md`**:frontmatter 的 `tools`(从 owns/does_not)、`skills`(从 roster.skills + plugins)、`mcpServers`(从 toolhands.targets)、`model`、SOUL 摘要。一次声明、处处派生,物理永不手写。

### 四、日常操作路径(flat Max ②,简化人操作)
```
brain-mcp(hand persona,失明)  ←—  一个交互式 CC = driver(flat Max ②)
   │  /work [n]  (slash command):
   │   1) my_work 拉派给我的 ready 卡(≤n)
   │   2) 每张卡读 assignee → spawn @<role> subagent(tools 从 owns)、scope 到该卡
   │   3) ≤3 张并行(in-session parallel subagents)
   │   4) 每个 subagent 做完 → 摘要回 driver
   │  hook(PostToolUse on Task / Stop):自动 kanban_complete/report 回写 board
   │  撞 7 硬门 → 仍人工 YES(kanban_block,不自动)
   └  看板态:driver 调 kanban_digest / webui 看全局
```
- **人只敲 `/work`**(或盯审硬门);拉卡→按角色起 subagent→执行→回写,自动化。
- HITL 7 硬门保持人工(governance_check + kanban_block)。

### 五、并行选型(全 flat Max ②;★避开 ③)
| 机制 | 引擎/成本 | 并行 | 何时 |
|---|---|---|---|
| **in-session subagents** | **② flat** | ~3(40K/个) | **默认**,一批卡 |
| **Agent Teams(实验)** | **② flat** | ~5–10,原生 split-pane 监控、teammate 互发消息 | 要更多并行/可视监控(待稳定) |
| ~~tmux + `claude -p` headless~~(claude-squad/tmux-orchestrator) | **🔴 ③ 计量**(6-15 后单独计费) | 5–10 | **避开**——违"flat Max 省钱"目标 |
| tmux + **交互式** claude(多 driver) | ② flat | 手动 | 多项目/多 worktree 并排,手动盯 |

> **关键澄清**:你最初想的"tmux 做并行"——业界那套(claude-squad)用的是 **`claude -p` headless = ③**,正是你要避开的。**flat-Max 对齐的并行 = in-session subagents / Agent Teams(②)**,不是 tmux+headless。

### 六、计费安全边界(6-15 政策;创始人要求绝不走 API 计费)
分界线只有一条:**"程序化入口"(`claude -p` / Agent-SDK / CC GitHub Actions)→ 计量池(③);"交互式"(你在场的 CC)→ flat 订阅(②)。**

| 组件 | 性质 | 计费 |
|---|---|---|
| `/work` slash + **in-session subagent** | 在交互式会话内(Task 工具起,**非另起 `claude -p`**) | ✅ ② flat,**不计量** |
| SessionStart / 回写 hook | shell 脚本(非 Claude 调用) | ✅ 不计 |
| Hermes chat / notifier / 看板审批 | Hermes ① LKEAP + 写 board 信号(非 Anthropic) | ✅ 不碰计量池 |
| ~~"看板点审批 → CC 自动执行(无人在场)"~~ | = 程序化触发 CC = `claude -p`/SDK | 🔴 **③ 计量 → 红线,禁** |

- **唯一会掉计量池的动作 = "让 CC 在你不在场时自动跑"**(headless/SDK)。**禁。** CC 执行恒需"你在场的交互式会话"(`/work`)。
- 副注:flat Max 有用量上限,并行 subagent 烧得快可能被**限速**(等一等),但那是节流,**绝不变成按 API 价计费**。

### 七、审批面 = Hermes chat(① LKEAP,pull),不强制飞书
- 硬门审批 **上浮到 Hermes chat(webui)**:Hermes 每轮 `kanban_digest` 刷板 → chat 里报"待你 YES 的硬门 + ready 批次" → 你**就在 chat 回**"X 批、Y 驳" → Hermes(单写者,ADR 0009)写回 board。
- **计费**:Hermes=① LKEAP,**审批零 Anthropic 计费**(比飞书更省、更顺架构)。
- **取舍(pull vs push)**:chat 是**拉**(你主动开 chat 看);飞书是**推**(不在时 ping 你)。选 chat-only = 单一触点、不用飞书,换"我有空才看"。要"不在时被叫"又不想飞书 → 最小加 **webui 待办角标/浏览器通知**(可选后续)。
- **谁执行(再钉一次)**:**①-class 卡** 批准后 **Hermes 自己干(免费,无 CC)**;**②-class(要 Opus)卡** 必须你开 CC `/work`(flat ②)。看板/chat 只做**审批 + 通知**,不触发 CC 跑。

### 八、CC work-mode 声明在 OC(声明全在大脑)+ 一键安装
按 one-creator 定位(ADR 0005/0007:声明全在 OC,物理永不手写),**CC 的工作模式声明在 `team/harness/cc/`**(新建目录;"harness"=CC/Codex 运行时,与 roster/engines/toolhands 正交):
- 内容:`commands/work.md`(/work)·`hooks/{session-start,report-back}.sh`·`settings.fragment.json`;**subagent 角色文件不手写,从 roster 的 owns/does_not+skills+mcp 派生**。
- **一条命令安装**:`team/scripts/project.sh cc --apply`(扩展现有 projector)→ 生成 `~/.claude/agents/<role>.md` + 装 `/work` + 合并 hooks + 注册 brain-mcp 手面。之后任意 `cd <project> && claude` 即带 OC work-mode。
- 详见 `team/harness/cc/README.md`。

## Consequences

- **好**:flat Max ② 上拿到 per-卡真收窄(#1 含内置、可硬锁只读角色)+ 隔离视野 + 自动清理 + 并行 + 操作简化(`/work` + hook);零 ①/③;team `owns` 直接变工具授权。
- **坏 / 代价**:in-session 并行 ~3 上限(40K/个);Agent Teams 实验(无会话恢复、一次一队);**无 `SubagentStop` hook** → 回写用 `PostToolUse(Task)`/`Stop`;subagent 结果是摘要(丢原始细节);**写角色仍有语义残留**(白名单管"有啥工具"不管"拿它干啥",剩的是不可根治的语义重叠,事后兜)。
- **诚实纠错**:本 ADR **纠正 ADR 0011 §#1**(subagent 能收内置工具)。0011 的 #2/#3/#4 结论不变。
- **后续动作**:
  0. **CC work-mode 声明已建** `team/harness/cc/`(README + commands/work.md + hooks + settings.fragment)——声明在 OC,见 §八。
  1. **扩 projector `team/scripts/project.sh cc --apply`**:遍历 roster 生成 `~/.claude/agents/<role>.md`(tools 从 owns/does_not 最小授权、skills、mcpServers、model)+ 装 `/work` + 合并 hooks + 注册 brain-mcp 手面。**一条命令装好 CC work-mode。**
  2. (含在 1)`/work` slash + SessionStart surface + 回写 hook 已有模板(`team/harness/cc/`),projector 物化到 `~/.claude/`。
  3. **审批面**:Hermes chat 每轮 surface 待审硬门(§七);可选 webui 待办角标做 push。
  4. **Codex 对等机制待查**(subagent 是 CC 特性;Codex 的隔离/工具收窄另核)。
  5. (可选)Agent Teams 稳定后评估替代 in-session subagents 做更大并行 + 可视监控。

## Links

- 依赖:**0011**(四道收窄;本 ADR 纠正其 #1、并用 subagent 在 ② 上 enforce)、**0012**(owns/does_not → subagent tools 白名单)、**0009**(Hermes 编排 / 手 report;driver CC 是手侧)。相关:**0002**(②flat/③避免 = 成本对齐依据)、**0007**(projector ③层,新增 CC subagent 目标)。
- CC 文档(调研,latest 2026):
  [subagents](https://code.claude.com/docs/en/sub-agents)(tools 白名单含内置 + 隔离 + teardown + 并行)·
  [skills/slash](https://code.claude.com/docs/en/skills)(`$ARGUMENTS` 自定义命令)·
  [hooks](https://code.claude.com/docs/en/hooks)(PostToolUse/Stop;无 SubagentStop)·
  [agent-teams](https://code.claude.com/docs/en/agent-teams)(实验,② flat 原生并行)·
  [headless](https://code.claude.com/docs/en/headless)(`claude -p`=③,6-15 后单独计费,**避开**)。
- 业界 subagent 工具最小授权:VoltAgent/awesome-claude-code-subagents;事故案例(全工具 agent 跑 git reset 毁工作)→ "每个 agent 显式 tools 行"。
- Kanban:(讨论中直接拍板,无对应卡)
