---
doc: design
title: "手侧命令面 — /team 管能力 · /work 管 A2A Task(兼容 Hermes 卡)"
status: current
adrs: ["0038", "0037", "0033", "0013", "0009", "0077"]
last_reconciled: "2026-07-28"
---

# 手侧命令面

> **当前状态:**已部署命令仍按 Hermes 看板/卡工作。**目标(P0 已冻结):**`/work` 的对象升为
> A2A Task,Hermes 卡仅是一个 backend 的 native detail;以下明确分“目标语义”和“现行实现”,
> 避免把尚未上线的工具写成可用。
> 手(CC/Codex/… L2 通用手)消费 OC 的入口 = **两条 slash 命令**。本文讲"手怎么用 OC",
> 与"卡怎么产生"([card-sources](card-sources.md))、"卡怎么执行"([execution-model](execution-model.md))、
> "大脑侧意图纵切"([interaction-alignment](interaction-alignment.md))分层。决策史见 ADR 0038;行为以代码为准。

## 0. 四条一等命令,按对象切

手侧四条一等命令(创始人 2026-07-04 拍板;本体 `team/core/commands/{work,team,learn,brain}.md`,已升 `kind:command`),**判据 = 操作的对象**:

| 命令 | 对象 | 心智 |
|---|---|---|
| **`/team`** | 队伍(角色池 + 你这只手的本地队) | operate **ON** the team —— 看/问/议/配 |
| **`/work`** | Task(现行兼容:Hermes 看板卡) | operate **ON WORK** —— 建/派/领/干 |
| **`/learn`** | 学习回流(session→skill) | 蒸馏这次学到的,人工门进资源中心(详 [`learning-lines.md`](learning-lines.md)) |
| **`/brain`** | 大脑速览(只读) | 这只手被 OC 加了什么、怎么用、去哪操作 |

> **队伍/能力的事 → /team;有状态工作的事 → /work;学到的 → /learn;查控制内核 → /brain。**
> 本章聚焦干活面(/team /work)的机制;四轴正交基的完整论证见 [`interaction-alignment.md`](interaction-alignment.md) §4。
> 治理全局 roster 走"跟 team-builder 聊"(大脑侧)。

### 0.1 大脑侧管理入口统一为 profile

管理系统本身不继续增加 slash 命令;按被管理对象进入具名 profile:

| Profile | 管理对象 | 能力边界 |
|---|---|---|
| `team-builder` | Team 角色/Agent/Engine/资源 | 可写 Team as-code,调用 team-ops |
| `workflow-builder` | 声明式 workflows | 可写 workflow as-code,调用 workflow-ops |
| `infra-manager` | Machine/Hand/Component 与恢复声明 | founder 在 Cockpit 显式选择后可直接写 Infra as-code;也可在 Hermes WebUI 使用 |
| `project-learner` | 项目组合与注意力错配 | 只诊断/建议,零写能力 |

入口统一为 profile:Cockpit 固定模式或 `hermes -p <profile> chat`。自动分诊只会走零绑定咨询 profile;
`infra-manager` 必须由 founder 显式选择“管理基建”,不会从普通问答自动升级成写操作。

## 1. Task Plane 目标命令(P0,未实施)

| 用法 | 语义 | 能力 |
|---|---|---|
| `/work new <任务>` | SendMessage + `tracking=required`;必建 assigned=self 的 Task | create-self |
| `/work delegate <agent> <任务>` | 向平级 Agent 发单 Task | delegate |
| `/work plan [<coordinator>] <目标>` | 草拟并确认同 context 的 Task 图;coordinator 可空/可非 Hermes | orchestrate |
| `/work` | 列/领当前 Agent 可执行 Task | execute |
| `/work <task-id>` | 继续指定 Task | execute |
| `/work retry <task-id> [补充要求]` | 新建同 context Task并直接引用旧 Task;不复活终态 | create-self/delegate |

简单即时对话允许只返回 Message;显式 `/work new` 是用户要求持久跟踪,必须创建 Task。

### 1.1 与现行命令的兼容

- 现行 `/work plan` 继续通过 `team_commit` 落 Hermes 卡,以后变 Hermes orchestrate adapter;
- 现行 `/work <卡号>` 在兼容层解析为 legacy Hermes Task;
- `run_id/work_signal` 继续是 Hermes adapter 内部机制,不升级为 A2A core 字段;
- 退役旧语义前必须有真实消费者观测,不一次性改名切断手。

## 2. 现行两种干活模式(代码已部署)

| | 本地(默认) | 看板(显式) |
|---|---|---|
| 触发 | `/team enable` 组好队 → **直接对话**(无命令) | `/work plan` |
| 机制 | 手原生委派给可见的角色 | 拆卡 → board → dispatcher → `/work` 领卡 |
| 特点 | 快 · 交互 · 单手 | 异步 · 多手 · 审计 · 回流大脑学习 |
| 代价 | 不经大脑(不学/不留痕) | 协调成本 |

**"看板只在跨边界时出现"**(card-sources §0)在此被**结构性变成默认**:本地干活无命令、上板要显式 `/work plan`。
跨边界(① 跨时间留着改天 ② 跨手派别人 ③ 跨视野要人看见)才值得付协调成本;单人·当场·一气呵成 → 别上板。

## 3. `/team` —— 队伍

| 用法 | 干什么 | 底层 |
|---|---|---|
| `/team` | 看团队树 + 资源(标 kind / 已开-未开 / 谁是 orchestrator) | `team_surface`/`team_roster` |
| `/team <问题>` | **只读咨询**:谁来干 / 结构 / 可行性 / 缺啥能力 / **为这任务该开什么**(推荐,不动手) | `team_surface` 描述路由 → team-consult;`equip.py` 当推荐引擎 |
| `/team discuss <议题>` | 多角色异步议事出纪要 | `team_discuss` → team-discuss(chair) |
| `/team enable <资源…>` | **开**:经 brain-mcp 写脑侧 squad + 本地缓存(按 slug)→ CC 的 PreToolUse 门 live 读 → **同会话即时放行**;持久 + 跨机 | brain-mcp squad_set + squad 缓存 |
| `/team disable <资源…>` | **关**:脑侧 squad 去掉 + 本地缓存 → 门即时拦该角色 | brain-mcp squad_set + squad 缓存 |

**读写分明**:`<问题>` 只读(含"该开什么"的推荐)· `enable/disable` 才写。没有 suggest —— 推荐归 consult、执行归 enable。

### enable/disable 的三条性质
1. **统一一对动词覆盖多 kind**:`profile` + `skill` + `mcp` + `plugin`,按 v2 注册表 `kind` 字段**自动投到对的可见位**。
   不在本面:`cli`(共享态二进制如 gh,一次装全手共用)、`toolset`(Hermes 原生、脑侧绑角色)。
2. **enable = 暴露 spec,执行交给手**:OC 只保证"手能看见这个资源",**怎么用(subagent 自动委派 / 读作上下文 / 手动调)由手与平台决定**——不锁死 CC subagent(守"执行层可换"使命)。"subagent" 只是 CC 的兑现方式;Codex 上"看见 profile"可能是 AGENTS.md 一条目,由各平台 adapter 决定。
3. **本地开关 = 零后台往返**:见 §4 物化。

## 4. `/work` —— Hermes 看板 / 卡(现行兼容实现)

| 用法 | 干什么 | 底层 | 面 |
|---|---|---|---|
| `/work` | 工作台 + 领下一张 ready 卡执行 | `work_next`/`work_context`/`work_signal` | 任何手 |
| `/work plan [<orchestrator>] <目标>` | 拆卡(见下) | `team_surface` + `team_commit` | **cockpit-only** |
| `/work <卡号>` | 干指定的某张卡 | `work_*` | 任何手 |

### `/work plan` = 软分派 / 硬落卡
- **软分派(选模式 = Opus 读自然语言)**:
  - **一句话 → 单卡 park**(= 旧 /track,跳过编排机器)。
  - **目标 → 完整拆解**:进**任意持 `kanban-orchestrator` 能力的角色**(非 cto 专属;可 `[<orchestrator>]` 显式点名)→ 大团队**两阶段路由**(选 division → 部门内拆,奔 100+)→ **深度无限递归**(子树落同板)。
- **硬落卡(真写 = 点头门)**:无论软分派选哪种模式,**真落卡永远等创始人显式点头**才 `team_commit`(单写者,ADR 0009)。
  → 软分派只决定**草案**长什么样;选错当场看得见、可改;**没点头前 board 上什么都没发生**。
- **头部带边界纪律**:"先问:这要不要上板?"(card-sources §0)。
- **cockpit-only**:`team_commit`/`team_surface` 是 `is_orchestrator()` 闸的座舱意图;打工手跑 `/work plan` 得到干净"不在本面"。

### 跑卡时的收窄壳(spawn 时注入,不写死进 profile)
`/work` 干卡:assignee 须在本项目 squad(全加载 + PreToolUse 门按 squad 放行,见 §4)。门挡了就 `/team enable <assignee>`(即时生效,无需重启)再 spawn;spawn 时**临场注入**:本卡 scope + "不碰 board(I/O 归 driver)" + suggest-not-create。
→ profile 文件本身 = **干净 spec**(无"卡"字样);card 收窄只在执行卡这条路径出现。

## 5. 物化:全加载 + 运行期硬门(选 B)

CC **不热重载** agent(会话启动定死注册表;实测 mid-session 物化的角色 `Agent type not found`)。故弃"文件增删"模型,改**全加载 + 运行期门**:

```
一次性静态装(apply.sh)
   全部角色 spec → 库 agents-library/ + 可见位 agents/(CC 启动全进注册表)

运行期门(PreToolUse oc-squad-gate;每次 Agent 调用)
   读本项目 squad 缓存 → 非 squad 的 OC 角色 → permissionDecision:deny(内置 agent 放行)
   选 B:未配置 squad = 全拦 OC 角色 = 就当没 team

enable/disable(/team)
   改脑侧 squad + 本地缓存 → 门每次 live 读缓存 → 即时生效、零重启
```

- **CC = 全加载 + PreToolUse 硬门**:物理全装(无文件增删 → 绕开 CC 不热重载),运行期由门按 squad 放行/deny。enable 改缓存 → 门 live 读 → **同会话即时生效**。
- **Codex = 只装 squad 的 .toml**:Codex 的 PreToolUse 不覆盖 subagent 调用、SubagentStart 不能 block → 无 hook 硬门,故用**文件在不在**当门:adapter 只写 enabled 角色的 `agents/<role>.toml`,B 未配置=不写=没 team;改 squad 要重 apply(Codex 无 live 门)。spawn 显式-only。
- **enabled 集 = 脑侧按 slug 存的 squad**(`projects/<slug>/squad.yaml`),**不进 as-code `roster.yaml`**(roster=池子真相;squad=这项目开了谁)。
- **平台差异收在 adapter**(ADR 0007):CC=门、Codex=文件;同读一份脑侧 squad,殊途同归到"用什么 enable 什么"。

### 4.1 持久化/生命周期(中心化,ADR 0039)

squad 真相**脑侧按 slug 存**(`hermes-home/projects/<slug>/squad.yaml`,随 hermes-home git 备份),手经 brain-mcp 取 —— 因执行手与脑**不一定同机**、项目**不一定是 git**(押项目 git 的本地文件方案不成立)。详见 [per-project-home](per-project-home.md)。

| | 存哪 | 生命周期 |
|---|---|---|
| **项目 squad(唯一真相)** | **脑侧** `projects/<slug>/squad.yaml` | enable/disable 经 brain-mcp 写它 = 持久 + 任何手按同一 slug 可见 |
| **手侧 squad 缓存** | `~/.claude/.oc-squad/<slug>.json`(可弃) | SessionStart / oc-cc.sh 启动前 sync 从脑刷新;**门 live 读它** |

- **跨 session/换机恢复**:真相在脑、按 slug 一拉就回;手侧缓存兜底(脑暂不可达用旧缓存,门照判)。
- **写脑即持久 + 跨机可见**:故无 `/team save`;押项目 git 的 `.oc/squad.yaml`(早期版)已作废。
- **项目侧只留 `.oc/` slug 锚**(免 git);其余每项目资产(身份/记忆/squad)全在脑侧按 slug。
- **对齐最早设计**:system-model §two-projection-paths 的 skill 侧早用 `skills.disabled` 兑现"装全→默认 disabled→选择打开";本面把 profile 侧补齐(全加载 + 门)。

## 6. 安全护栏
- **无风险审批门**(2026-07-28 拆除旧「7 硬门」):手不再背动作黑名单。真实保护 = **结构性隔离**(手拿不到 push 主干/钱/prod 凭证)+ **验证门**(tests/CI/健康检查不绿就不放行)。历史设计见 [`../research/hitl-governance.md`](../research/hitl-governance.md)。
- **单写者**:board 结构只大脑写;手只 `work_signal` 自陈,不直接 complete/改卡(ADR 0009/0010)。
- **点头门**:`/work plan` 落卡、`/team enable` 装资源 —— 默认建议、等创始人确认才真动手(工作流确认,非风险审批)。

## 7. 边界与不变式(防漂移)
- 大脑意图(读面 `brain-mcp/intent/serve/team_read.py` · 控制面 `brain-mcp/intent/control/{dispatch,work_api}.py`)不随命令面改(命令是手侧消费层,glue-only)。
- 拆卡只活在 `/work`;`/team` 不再有编排入口。
- 推荐只活在 `/team <问题>`;`/team enable` 只吃具名资源(读写分明)。
- profile 文件保持纯 spec;card 收窄壳只在 `/work` spawn 注入。
- enabled 集(squad)真相在脑侧 `projects/<slug>/squad.yaml`(ADR 0039,brain-mcp 按 slug),不回写 as-code `roster.yaml`;手侧物化可弃;JIT 借的不写盘。
- create-self 不得隐式升级为 delegate/orchestrate;命令层不决定权限,Brain surface 决定。
- `/work plan` 的 coordinator 是 Task/Context 属性,不是永久 Hermes 主脑开关。

## 待补 / 证据
- 端到端:`/work plan` 单卡 + 完整各一、本地无卡委派 各跑通一次(ADR 0038 阶段 7)。
- 现状代码:`team/core/commands/{team,work}.md`(命令 spec)· `team/materialize/compile/cc/apply.sh`(物化)· `brain-mcp/intent/serve/team_read.py`(team_surface/roster 读面)+ `brain-mcp/intent/control/dispatch.py`(team_commit)+ `brain-mcp/intent/control/work_api.py`(work 意图)· `team/team-ops/recommend/equip.py` · `team/materialize/model/roster_resolver.py`。
- Task Plane 实施时再改命令本体;P0 不让现行 `/work` 宣称不存在的 `task_send` 已可用。
