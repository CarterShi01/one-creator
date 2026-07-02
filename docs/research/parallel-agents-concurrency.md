> ⚠️ **历史调研档(去锚定,无权威)。** 一次性调研/落地记录/被取代的旧设计;系统现状以 docs/design/ 为准。

# 并行 Agent 与并发隔离 —— 调研结论与 one-creator 落点

> 调研日期 2026-06-05。问题起点:webui 里一个 agent 在项目 A 跑时,切到另一个聊天/切项目被拦,
> 提示"agent 跑期间不能切换"。本文回答:这是为什么、业界怎么做、one-creator 该走哪条路。
> 一句话:**业界靠"每个并行 agent 一个隔离工作区 + 独立进程"做并发;隔离深度按是否跑运行时分两档
> (worktree / 容器)。交互聊天的串行是 `terminal.backend=local` 的固有约束,不是 bug。**

---

## 1. 根因:local 后端 = 一个共享终端

Hermes 的 `terminal` 工具在 `backend: local` 下,前台 agent 和它的子 agent **共享同一个长生命周期容器**:
**"one bash, one /workspace, one set of installed packages"**(见 `vendor/hermes-agent/tools/terminal_tool.py`)。

推论:
- webui 的交互大脑只有**一个前台 loop、一个终端、一个 cwd**。
- 项目 A 正跑命令时,"切项目" = 要把这唯一的 cwd 挪到 B → 等于抽走正在执行命令脚下的地毯 → 被拦。
- 新版 webui 允许**开**多个会话让流各自跑,但**一旦动终端就共享那一个** → 真正的并行执行做不到。

**结论:local 下,"多个真正并行干活的交互聊天"做不到 —— 这是"单一共享终端"这个底层事实,不是 UI 限制。**

---

## 2. 业界怎么做并行 Agent(两条正交的轴)

并发不是靠"一个 agent 进程juggle 多个终端",而是**每个并行 agent 一个隔离工作区 + 自己的进程**。
两条正交的轴:

### 轴一:隔离深度(并行 agent 不互撞,用什么机制)

| 机制 | 隔离什么 | 不隔离什么 | 谁在用 |
|---|---|---|---|
| **git worktree** | 代码/文件(各自工作目录 + 独立 index,共享 object store;磁盘开销极小) | **端口、数据库、缓存、`.env`/密钥、浏览器状态** | **业界默认**:Claude Code(`-w`/`--worktree`,桌面版每会话自动建)、Cursor "Parallel Agents"、Claude Squad。甜区 2–4,上限 ~8–10 |
| **容器 / microVM 沙箱** | 运行时全套(进程、端口、DB、网络、密钥) | —(可一直隔到内核/VM 边界) | OpenHands(每任务一个 Docker 容器,用后即拆)、Docker Sandboxes(microVM)、Modal / e2b / Daytona |

### 轴二:编排模型(并行怎么发起)

- **多个独立交互会话(最常见)**:每个 agent 一个 worktree + **自己的进程**。Claude Code 的核心模型就是
  `claude -w feature-a` 一个终端、`-w bugfix` 另一个终端,人盯着各自跑。
- **任务队列 / 看板(自主 fan-out)**:dispatcher 派多个 worker 并行领活 —— Hermes 的 **kanban** 属于这类。
- **子 agent 委派**:一个 orchestrator 用 `delegate_task` / swarm 派 subagents 并行(但 local 后端下,
  subagent 仍收敛回同一终端,所以并行的是"推理/上下文",**不是文件/运行时**)。

---

## 3. ⭐ 决定性判据:worktree 够,还是必须上容器

worktree **只隔离代码,不隔离运行时**。业界硬规则(来源见文末 penligent / Google Cloud):

> **只改代码 / 跑少量测试 → worktree 够(且是默认)。
> 并行 agent 要真把应用跑起来(固定端口的 server、共享 DB、多服务栈、按分支隔离的密钥)→ worktree 不够,必须上容器。**

为什么并行 agent 比人更需要运行时隔离:**agent 不会像人那样"注意到端口撞了、数据脏了"**,它需要干净、可归因的反馈回路;一旦两个 agent 在同一台机器上同时起服务/迁移 DB,就是 race condition,而 agent 察觉不到。

**worktree 还有两个运维坑**:① 不会自动清理,要把 remove 纳入流程;② 共享同一个本地 DB / Docker daemon / 缓存目录 —— 这正是"代码隔离 ≠ 运行时隔离"。

---

## 4. 映射到 one-creator(该走哪条路)

| 你的需求 | 业界对应 | one-creator 落点 |
|---|---|---|
| 并行**改代码/文档**(不跑服务) | worktree × 并行进程 | **kanban + `--workspace worktree`** ✅ 标准模式 |
| 并行且要**跑应用**(服务/DB/端口/集成测试) | 容器 per task | **`terminal.backend: docker`** ✅ OpenHands 式;或每项目独立 dev 容器 |
| 想要 **N 个并发的实时聊天窗口** | N 会话 × N worktree × N 进程(Claude Code CLI 模型) | ⚠️ **webui 原生给不了**(单前台 loop)。要么 docker 后端,要么多开实例 |

要点:
- **kanban 的 worktree workspace = 业界 worktree 标准的一种编排封装**(dispatcher 派独立 worker 进程,
  各领自己的 worktree)→ 并行改代码的正解。
- **`terminal.backend: docker` = 容器隔离标准**(每次运行独立沙箱)→ 要跑运行时 / 要并发交互时的正解。
- **不要**期望"在 webui 里开 3 个实时聊天分别盯 3 个项目"开箱可用 —— 那是 Claude Code CLI 的模型,
  不是 Hermes webui 的模型。

---

## 5. 决策流程(避免走弯路)

```
要并行多项目?
        │
        ├─ 并行时要把应用跑起来吗(server / DB / 端口 / 集成测试)?
        │        │
        │        ├─ 不跑,只改代码/文档 ──→ kanban + worktree workspace(默认、最省事)
        │        │
        │        └─ 要跑 ──────────────→ terminal.backend: docker(或每项目独立 dev 容器)
        │                                  worktree 在这里会端口/DB 互撞,别硬撑
        │
        └─ 只是想要并发的"交互聊天"而非自主 fan-out?
                 └─ webui 单 loop 给不了;靠 docker 后端 / 多开实例,先想清是否真需要
```

**单人自托管、初期**:多数活儿是改代码 → 默认 **kanban + worktree** 起步;等出现"并行跑服务撞端口/DB"的
真实痛点,再切 **docker 后端**。这与 `CLAUDE.md` 的 local-first / 反锁死一致:先简单、按真实痛点升级。

---

## 6. 关联

- 终端后端 local vs docker 的隔离差异:见 `hermes-home/config.yaml` 的 `terminal:` 段说明。
- kanban 用法:见 `README.md`「看板」与 vendor 文档 `user-guide/features/kanban`。
- 隔离与"形态进目录"的边界纪律:见 `README.md`「目录」约定。

## 来源

- Claude Code — Run parallel sessions with worktrees: https://code.claude.com/docs/en/worktrees
- Git Worktrees Need Runtime Isolation for Parallel AI Agent Development (penligent.ai): https://www.penligent.ai/hackinglabs/git-worktrees-need-runtime-isolation-for-parallel-ai-agent-development/
- How to Use Git Worktrees for Parallel AI Agent Execution (Augment Code): https://www.augmentcode.com/guides/git-worktrees-parallel-ai-agent-execution
- Claude Squad — Run Multiple AI Agents in Parallel (DEV): https://dev.to/stevengonsalvez/claude-squad-run-multiple-ai-agents-in-parallel-without-the-mess-1hfl
- Best Code Execution Sandbox for OpenHands (Modal): https://modal.com/resources/best-sandbox-openhands
- Run multiple coding agents safely with git worktrees (Google Cloud / Medium): https://medium.com/google-cloud/run-multiple-coding-agents-safely-with-git-worktrees-c2d237dbd6b2
