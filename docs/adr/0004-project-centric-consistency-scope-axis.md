---
id: "0004"
title: "项目为核心的一致性:project = 唯一 scope 轴,roots 自动 + 显式覆盖"
status: accepted
date: 2026-06-10
deciders: [founder, architect]
consulted: [dev]
informed: [qa]
tags: [architecture, mcp, project, scope, roots, kanban, memory, parallelism]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-10 重构会话(项目为核心的一致性 + roots 核实)"
trigger: "异构客户端(CC=目录、Codex=选名)对'项目'定义不同;kanban 串项目;核实 CC roots 支持"
supersedes: null
superseded_by: null
depends_on: ["0002", "0003"]
related_to: []
kanban: ""
---

# 0004. 项目为核心的一致性:project = 唯一 scope 轴,roots 自动 + 显式覆盖

> **Y-statement**:在 brain-mcp 被多种客户端消费、而它们对"项目"定义各异(CC = 启动目录、
> Codex/桌面 = 聊天框选名)的背景下,面对"看板/记忆必须始终 scope 到同一个项目、不能串"的问题,
> 我们决定**把 project 定为唯一 scope 轴**:一个 canonical slug(约定 == 看板 == 记忆 namespace),
> 每个客户端把原生项目观映射到它;解析优先级 = **显式 project/board > MCP `roots/list`(CC 启动目录
> → git 仓库根 → slug)> 报错(绝不静默退全局看板)**。放弃"迁就单一客户端"与"全局 current board"。
> 以达成**一脑、N 项目、跨客户端一致、并行天然**,接受**`roots/list` 活体链路需 CC 端支持**(已核实现行 CC 支持)。

## Context and Problem Statement

ADR 0002 把中心移到 CC、Hermes 当 MCP 大脑;0003 定 brain-mcp 经 tailnet HTTP 暴露。随之暴露:
- **"项目"被客户端各自定义**:CC = 启动目录(path,隐式);Codex/Hermes/桌面 = 选的名字(name,显式)。
- **kanban 串项目**:工具原先用全局 `get_current_board()`,问看板会答错项目(实测 monge-ai)。
- **核实(纠正前一轮错误前提)**:[CC 官方文档](https://code.claude.com/docs/en/mcp)写明"服务端可调 MCP `roots/list`,返回 **Claude Code 启动时所在的目录**";`CLAUDE_PROJECT_DIR` 只注入 CC spawn 的 stdio 服务(对远程 HTTP 无效);`.mcp.json` 的 `cwd` 字段 [#17565 已 Closed-as-not-planned](https://github.com/anthropics/claude-code/issues/17565)(红鲱鱼,非我们需要的通道)。→ **`roots/list` 才是通道,且现行 CC 支持。**

## Decision Drivers

- 看板/记忆必须**始终 project-scoped、跨客户端一致**,绝不串。
- **零启动参数**:CC 用户只 `cd <项目> && claude`,不该记 flag。
- **client-agnostic**:接新客户端(Codex/桌面)只加一个 resolver,其余不动(同 `engines.yaml` 思路)。
- **并行天然**:多会话/多 worktree 并行时,共享一个脑、各自 scope。

## Considered Options

| 选项 | 优点 | 缺点 | 风险 |
|---|---|---|---|
| **A·project 唯一轴 + 多键解析(选中)** | 跨客户端一致;CC 零参数(roots 自动);Codex 选名走显式;并行天然 | roots 活体链路依赖客户端支持 | 客户端不报 roots 时退显式 param(已兜底) |
| B·每客户端各自一套 scope | 各自最贴合 | N 套、易串、维护爆炸 | 一致性破裂 |
| C·全局 current board | 最简单 | **串项目**(就是现状 bug) | 直接否决 |
| D·header-pin 每项目注册 | 不依赖 roots | 每项目一次注册、繁 | roots 已可用,降为兜底 |

## Decision Outcome

**选 A**。canonical **slug == 看板名(后续 == 记忆 namespace)**;`slug_from_path` 用 **git 仓库根**(故同 repo 多 worktree 归并到一个项目);未知 slug 首次使用**自动建空看板**(kanban_db.connect auto-init)→ **任何目录都是项目、零配置**。

**每请求解析优先级**(`brain-mcp/project.py`):
1. **显式 `project`/`board` 参数** —— 覆盖 / name-based 客户端(Codex 选名直接给)。
2. **MCP `roots/list`** —— CC 启动目录 → repo 根 → slug(**今天可用,CC 零参数**)。`roots/list` 是 **per-session**,故一个共享 HTTP brain-mcp 给 N 个并行 CC 会话**各自 scope**。
3. **报错**"请指定 project" —— **绝不静默退全局看板**。

### 并行模型(★创始人要求记住的点)

- **Claude Code 的工作单元 = 一个会话 = 一个主项目(启动目录)**;`--add-dir` 只是临时访问别的目录,主项目仍是启动那个,`roots/list` 也只返回这一个。"一个 claude 同时把 N 个项目当主上下文"——不是它的模型,也不该是(上下文会糊)。
- **跨项目并行 = 起多个 claude 会话,每项目 / 每 git worktree 一个**(tmux/tab、worktree-per-session、或 CC 后台 agent/web 端 spawn)。
- **brain-mcp 天然吃下并行**:N 个并行 claude 全连**同一个**共享 HTTP 服务,**每会话经 per-session `roots/list` 各自 scope** → 一脑、N 个并行项目作用域、互不串。同 repo 的多 worktree 经 git-root 归并到**一个**项目(共享看板),符合"并行做同一个项目"语义。
- **成本红线(ADR 0002)**:flat 并行 = 多个**交互式** CC(② flat Max,随便开);**非**无人值守 headless 舰队(③ 计量池/封号)。

### Hermes workspace 的归宿

| workspace 含义 | 命运 |
|---|---|
| 作为 Hermes 的 cwd(进哪个 repo 驱动手) | **退役**——CC 已在项目里,Hermes 不再 cd 进去 |
| 作为 project 这个 scope 概念 | **上浮成大脑的 project 解析/registry**(slug ↔ 看板 ↔ 记忆),这才是它活着的地方 |
| `oc-hands-workspace` 父目录 | 降为**约定**(放项目 repo 的整洁处),非必须;项目可是 CC 启动的任何目录 |

## Consequences

- **好**:看板/记忆始终 project-scoped、跨客户端一致;CC 零启动参数;并行天然;接新客户端只加 resolver。
- **坏 / 代价**:`roots/list` 活体链路要 CC 端真支持(已核实现行支持,但需活体冒烟);记忆 namespace 这一刀还没接(slice 2);Codex 的 name→slug resolver 待接(届时加别名表)。
- **后续动作**:
  - **活体冒烟**:CC 连 brain-mcp,在某项目目录下 `列出 ready 卡`,验 `via: roots` + board = 该目录 repo 名(验 `ctx.list_roots()` over streamable-HTTP)。
  - slice 2 memory 工具同样经 `project.py` scope(slug == 记忆 namespace)。
  - 可选 `hermes-home/projects.yaml` 别名/路径表(basename≠想要的 slug、或 Codex 选名 ↔ path 对齐时用)。
  - 实现:`brain-mcp/project.py`(resolver)+ kanban 7 个卡级工具改 async+ctx+project-scoped;selftest 11/11。

## Links

- **MCP roots 规范**:[Roots 2025-06-18](https://modelcontextprotocol.io/specification/2025-06-18/client/roots)
- **CC 支持 roots/list(核实)**:[CC MCP 文档](https://code.claude.com/docs/en/mcp)("server can call `roots/list`, returns the directory Claude Code was launched from")
- **cwd 字段红鲱鱼**:[anthropics/claude-code #17565 Closed-not-planned](https://github.com/anthropics/claude-code/issues/17565)
- 依赖 ADR:0002(中心移到 CC)、0003(暴露与鉴权);实现见 `brain-mcp/{project.py,server.py,selftest_project.py}`
- Kanban:（本决策在重构会话直接拍板,无对应卡)

---

## Addendum 1 — OC 不开 Hermes 原生 `sessionStrategy=per-repo`(2026-06-20, Sprint 4.P1)

**Context**:Sprint 4 Loop 体系复用度盘点 Explore 发现 `docs/memory-layering-cross-project.md §4` 推荐"开 Honcho/Hermes 原生 `sessionStrategy=per-repo`"作为项目记忆隔离的兜底机制,但 OC repo 的 `hermes-home/config.yaml` 未配此项;`sweep` 工具盘点也认证缺。

**Decision**:**OC 故意不开 `sessionStrategy=per-repo`,以本 ADR 0004 选定的 project resolver(`slug_from_path` + canonical slug + `roots/list`)+ `hermes-home/projects/<slug>/memory.md`(reflux 写,git-backed)+ 项目 repo 的 `AGENTS.md`(随代码走) 三段为项目记忆唯一来源**。

**Rationale**:
1. **已有等价机制**:本 ADR 已选 project 为唯一 scope 轴;`hermes-home/projects/<slug>/` 已经按 slug 切割记忆,**项目隔离的语义不缺**(memory_tools.py、reflux.py 均已 scope=project)。
2. **可移植 > vendor 自动**:`.git` + AGENTS.md 是跨机/跨工具携带的(CC↔Codex 经 git 总线协作,ADR 0009/ docs/cc-codex-collab-standard.md),`sessionStrategy=per-repo` 是 Hermes provider 私有,**撞 ADR 0033 反腐层方向**。
3. **避免双轨**:同时开 vendor session 隔离 + OC project resolver = 双源解释"同一文件夹归哪个项目";CLAUDE.md 已规定"冲突时项目层优先",但**双轨本身就是 hazardous**,直接选一条更稳。
4. **学习闭环已在 reflux**(ADR 0021):"嘴搬手"后的记忆回流走 reflux deposit → digest → reflect,**不需要 vendor session 自动累积**。

**Consequences**:
- ✓ OC 记忆完全在 git 可读路径(`hermes-home/projects/<slug>/memory.md` + 项目内 AGENTS.md),备份/移植无依赖
- ✓ 跨机协作(CC 在 Ubuntu / Codex 在 Windows)直接经 git 同步项目记忆,无需 vendor session 重放
- ✗ 失去 Hermes provider 自动 session 隔离的 trace(若以后需要可重审本 addendum)
- 任何"按理应该开 sessionStrategy" 的 PR 必须先废止本 addendum

**Validation**:`docs/memory-layering-cross-project.md §4` 推荐文字保留(供参考)但**不作行动指南**;有 CC 会话开始/审计时,以本 addendum 为准。

**Related**:Sprint 4 P1 决断;Loop 增强 plan `loop-hermes-oc-hermes-hand-agile-scott.md` §"接缝缺口裁决"。
