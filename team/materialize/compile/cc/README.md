# team/bridge/cc — OC 对 Claude Code 这个执行器(harness)的「工作模式」声明层

> **一句话**:CC 端要长成 OC 想要的样子(`/do` 提事 + `/next` 收轮到你的事为默认主入口,显式域入口 `/team` `/work` `/project` `/ocgoal` 兼容旧习惯 + 自动回写 + 接 brain-mcp 手面),
> 这些**不在 CC 本地手写**——按 one-creator 定位(ADR 0005/0007:声明全在大脑 OC),**声明在这里**,projector **一条命令**物化进 CC。
>
> 决策见 **ADR 0013**(subagent=per-卡收窄单元 + 操作路径 + 计费边界)、**ADR 0007**(声明→发现→物化三层)、**ADR 0012**(owns/does_not)。

## 为什么归 bridge/、为什么按执行器分目录
- **harness / 执行器** = agent 的运行时/CLI(Claude Code、Codex 都是一个 harness)。本目录 = OC 对**某个执行器的工作模式适配**,
  与 `bridge/` 已有的执行层关注点同族(`hands.yaml` = 引擎注册表 · `bridge.py` = 人驱动 worker),
  所以归 `team/bridge/<executor>/`(`cc` 现在,`codex` 将来)。与下列概念正交:
  - `roster.yaml` = 角色 + 能力(`description` 路由面 + bindings/selector) · `team/core/catalog.yaml` = 资源端点(skill/mcp/cc-plugin,ADR 0036 合并旧 tools.yaml/capability-descriptions.yaml/plugins.yaml) · `roles/<role>.md` = 角色身份。
  - 这些都不是"CC 该怎么操作"。**"CC 的工作模式(命令/hook/subagent 装配)"是执行器关注点 → `team/bridge/<executor>/`**。
  - ⚠️ 注意区分:组队**方法论**(seat-validator/模式/team-architect)在 `team/team-ops/`,不在这里;本目录只管"把声明投影到某个执行器"。
- 这是 ADR 0007 **③物化层**的 CC 目标声明源(物理 `.claude/` 永不手写,从这里 + roster 派生)。

## 目录内容(声明,不是运行实例)
```
team/bridge/cc/
├── README.md                 # 本文 = 设计
├── oc-init.sh                # ★一条命令初始化(tailnet 自检→条件 pull→cc --apply→brain-mcp 座舱自动注册→可选 Windows 手→登录提示)
├── tool-policy.yaml          # role→CC 工具类(read_only/read_test/write)最小授权映射(ADR 0013)
├── commands/                 # slash 命令 prompt 本体(清单以 capability catalog kind:command 为准)
│   ├── do.md                 # /do slash 命令(提一件事→一次摊开建活/拆图/配队→确认后同步后台)
│   ├── next.md               # /next slash 命令(先对账→再给出当前轮到你的卡/升级/验收)
│   ├── team.md               # /team 显式团队域入口(看团队/咨询/能力开关/议事)
│   ├── work.md               # /work 显式工作域入口(WorkItem/Card 域操作)
│   ├── project.md            # /project 显式项目域入口(Project 声明/物化)
│   └── ocgoal.md             # /ocgoal 显式目标域入口(Area/Goal/Focus)
├── hooks.yaml                # ★CC hooks 声明注册表(config-as-code):声明挂哪些 hook;projector 全读
└── hooks/                    # hook 脚本(由 hooks.yaml 引用,名→ ~/.claude/hooks/oc-<name>.sh)
    ├── session-start.sh      # SessionStart:surface 我的队列 + 待审硬门(pull)+ 跨机声明漂移自检
    ├── report-back.sh        # SessionStart:回写纪律(做完的卡必回写 board)
    # reflux-deposit hook 已退役:学习提醒交给 Claude Code auto memory;OC 只保留显式 learn_deposit / /learn 落点
```
> 加一个 hook = `hooks/` 放脚本 + `hooks.yaml` 加一条 entry,**不改 projector**(范式可扩展;
> scope=global 全装 / role / project 预留;**gate=oc-session 把 hook 限定在 OC 工作会话**)。
> ★三个都落 **SessionStart**:`additionalContext` 对 **Stop 非法**(会报 Invalid input),非阻塞提醒只能落 SessionStart 当 standing 纪律。
> ★三个都 **gate:oc-session**:仅 `oc-cc.sh` 启动(置 `OC_SESSION=1`)的会话触发;日常 plain `claude` 静默放过。
> settings.json 由 projector 从 `hooks.yaml` 生成(含 **prune**:删了/改了的旧 oc hook 重 apply 即清),不再手写 fragment。
> ⚠️ **subagent 角色文件不在此手写**——从 `roster.yaml` 的 `owns/does_not`(→ `tools:` 白名单,ADR 0012/0013)
> + `skills`(→ `skills:`)+ `mcp`/tools(→ `mcpServers:`)**派生**。projector 生成 `~/.claude/agents/<role>.md`。

## 一条命令安装(扩展现有 projector)
```bash
team/bridge/project.sh cc --apply
```
它做四件,把 OC work-mode 物化进 **用户级 `~/.claude/`**(装一次,所有 project 的 CC 都有):
1. **subagents**:遍历 roster → 生成 `~/.claude/agents/<role>.md`(`tools` 从 owns/does_not 最小授权;只读角色锁 Read/Grep/Glob,写角色给最小写集;`skills`/`mcpServers` 从 roster/tools)。
2. **commands**:从 `team/core/catalog.yaml` 的 `kind:command` 投影 `core/commands/<name>.md` → `~/.claude/commands/`(于是有 `/ask` `/do` `/next` `/result` `/learn` `/brain` 及显式域入口 `/team` `/work` `/project` `/ocgoal`)。
3. **hooks**:读 `hooks.yaml` 注册表 → 把每条声明的 hook 复制为 `~/.claude/hooks/oc-<name>.sh` 并幂等**合并**进 `~/.claude/settings.json`(声明驱动,加 hook 零代码改动)。
4. **brain-mcp 手面**:注册 `claude mcp add --scope user brain-mcp …`(默认 hand persona,ADR 0011 失明)。

→ 之后任意 `cd <project> && claude`:自动带 OC slash 命令、角色 subagent、surface/回写 hook、连 brain-mcp 手面。

## 跨机部署:CC 不在 OC 同机(如另开一台 Mac)

这套设计**天生与「CC 跑在哪台机」无关**——因为三件事走三条不同通道,没有一条绑死同机:

| 面 | 内容 | 传输 | 绑机器吗 |
|---|---|---|---|
| **声明面** | roster / tool-policy / harness 模板 | **git**(one-creator repo) | 否——哪台机 clone 都一样 |
| **协调面** | board / memory / roster 活值 | **brain-mcp over Tailscale**(`OC_TS_IP:8930`) | 否——用 tailnet IP 不是 127.0.0.1 |
| **执行面** | CC 本体 + Max 登录态 | **本地** | 是,但本就该本地 |

`--apply` 是**纯文件生成、零 Claude 交互**,所以它在 Mac 上一样跑;它读 git 同步来的声明,写**那台机自己的 `~/.claude/`**。"声明在脑、物理本地物化"这条原则天生为多机准备。

**这正是已立的「跨机协作标准」(`docs/cc-codex-collab-standard.md`)**:Mac 跑 CC = "工作/执行机"(同 Windows/Codex,只是手换成 CC)——
- Ubuntu/OC = **设计 + repo 权威**(Hermes、kanban_db、单写者编排、push 声明),**全部不动**。
- Mac = 执行机:对**大脑 repo(one-creator)只读/pull**(皇冠明珠不给 push);对**它开发的 project repo 可读写 push**(那是它的活)。"只读"针对**大脑 repo**,不是所有 repo。
- Mac CC 在 Hermes 视角 = **又一只外部手(report-only 异步 subagent)**,位置无关(契合 Hermes-中心 pivot)。
- **认证**:Mac 用它自己的 Max **交互登录**(`claude`),**不需要 Ubuntu 容器那套 copy 凭证黑魔法**——那是容器没法交互登录的 workaround。本机登录反而是更正的 ② 路径,无 headless、无封号。

### 一条命令上新机
```bash
tailscale up                                              # 入网(同一 tailnet 才够得着 brain-mcp)
git clone git@github.com:CarterShi01/one-creator.git && cd one-creator   # 取声明(对此 repo 只读)
OC_TS_IP=100.80.85.62 bash team/bridge/cc/oc-init.sh    # 自检→pull→cc --apply→brain-mcp 座舱自动注册
# brain-mcp 已由 apply.sh 自动注册(无需手敲);之后只剩登录(脚本不替你做):
#   claude        # 首次交互登录(自己账号)
```

### #1 项目身份寻址 + Storage/Brain 对齐

项目身份由 Project 业务模块解析，但物理地址只由 Storage Catalog 给出。Hand 只提交
project slug/ref，不拼 `HERMES_HOME`、DB 或 Backlog 路径。

**一个目录本身就是一个项目(Codex 桌面端式):你打开 / 启动 CC 的那个目录就是项目,不要求 git、不要求 marker、不向上追溯。**
项目根 = 在 git 仓库内时取 **repo 根**(于是一个 repo 的所有 worktree/clone 是同一个项目),否则就是**目录自己**。在项目根上按身份解析 slug:
1. **`.oc-project`**(项目根放一行 = 规范 slug)——显式覆盖,与主机/clone 目录名/是否 git 都无关;**自定义 slug 或跨机对齐时用**。
2. **git `remote.origin.url` 仓库名**——身份派生;一个 repo 的**所有 clone/worktree 无论本地目录叫什么**都归一(跨机关键)。
3. **目录自己的 basename**——**零配置默认**:任意普通目录 = 以它文件夹名命名的项目。

→ 跨机时，绝对路径可不同；`.oc-project` 或 remote-derived slug 将它们归一为同一
Project ref。Brain 再通过 Storage `project.registry` / `work.unit` 解析真正存储位置。

#### 手侧与 Brain 的唯一 join key

CC/Codex 把解析后的 Project ref 传给 Brain；Brain 去 Project Registry 与 Storage Catalog 寻址。
Hermes WebUI 中的原生 board 不是 OC Project/Card 的 join key，也不是兼容后端。

每张 OC Card 必须带 roster Role/assignee。`role_hand` 决定它归属哪只 Hand；
CC/Codex 通过 `/work` 拉取，Hermes Role 由 Gateway/cron/外部事件明确启动。

### #2 版本戳 + 漂移自检,杜绝「Mac 声明陈旧」
多机最常见坑:你在 Ubuntu 改了 roster,Mac 还按旧角色/旧工具跑。机制:
- `--apply` 物化时写 **`~/.claude/oc/harness-version`**(手全局戳收进 CC 配置目录 `oc/`,ADR 0041;记 `sha`=本次声明的 git HEAD、`repo`=仓库路径、`agents`=生成的角色)。
- **session-start hook** 每次开场读它,比对仓库当前 HEAD(**纯本地、不联网**):落后就在 surface 里加一句
  `⚠️ OC 声明已变…先 git pull 再 --apply 重新物化`。便宜、自动、不烦人。验证:`selftest_projector.py`(18/18,含漂移用例)。

## 计费安全(ADR 0013)
本工作模式**全程交互式 ②(flat Max)+ shell hook(非 Claude)+ Hermes ①**,**不含任何 `claude -p`/Agent-SDK/headless** →
**不掉 6-15 的 API 计量池**。审批走 **Hermes chat(① LKEAP,pull)**,不强制飞书。详见 ADR 0013「计费安全边界」「审批面」。

## 现状 / 待落地
- ✅ 本目录 = 声明 + 命令/hook 模板 + `tool-policy.yaml`(role→CC tools 最小授权)。
- ✅ **`project.sh cc --apply` 已实现**:生成 `agents/<role>.md`(tools 从 tool-policy 最小授权、skills/mcp 从 roster;
  只读角色锁 Read/Grep/Glob、写角色最小写集、非 claude-code Hand 跳过)+ 装 OC slash 命令 + hooks + 合并 settings(幂等)+ 打印
  brain-mcp 手面注册命令。验证:`python3 brain-mcp/selftest_projector.py`(14/14)。subagent **不带看板工具**(board I/O 归 driver,失明最大化)。
- ✅ **跨机就绪**(CC 可跑在另一台机如 Mac):`oc-init.sh` 一键上新机;**#1** board 按 repo 身份寻址
  (`project.py`:marker>remote>basename,17/17);**#2** 版本戳 `oc/harness-version` + session-start 漂移自检(18/18)。详见上「跨机部署」。
- ✅ **brain-mcp 注册已自动**(apply.sh 内置 P1 块,座舱 :8932 默认 / `OC_BRAIN_PORT=8930` 失明);装好后只剩设 `OC_TS_IP` + 首次本机 `claude` 登录。
- Codex 对等 = 未来 `team/bridge/codex/`(其隔离/工具收窄机制另核,ADR 0013)。
