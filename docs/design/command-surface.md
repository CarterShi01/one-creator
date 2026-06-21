---
doc: design
title: "手侧命令面 — /team(队伍)↔ /work(看板/卡) + 本地/看板两模式"
adrs: ["0038", "0037", "0033", "0013", "0009"]
last_reconciled: "2026-06-22"
---

# 手侧命令面

> 当前状态(目标态;实现按 ADR 0038 分阶段落地,迁移期默认全 enabled 保零回归)。
> 手(CC/Codex/… L2 通用手)消费 OC 的入口 = **两条 slash 命令**。本文讲"手怎么用 OC",
> 与"卡怎么产生"([card-sources](card-sources.md))、"卡怎么执行"([execution-model](execution-model.md))、
> "大脑侧意图纵切"([interaction-alignment](interaction-alignment.md))分层。决策史见 ADR 0038;行为以代码为准。

## 0. 两条命令,按对象切

手侧只有两条命令,**判据 = 操作的对象**:

| 命令 | 对象 | 心智 |
|---|---|---|
| **`/team`** | 队伍(角色池 + 你这只手的本地队) | operate **ON** the team —— 看/问/议/配 |
| **`/work`** | 看板上的卡 | operate **WITH** the team —— 拆/领/干 |

> **队伍的事 → /team;看板卡的事(含拆卡)→ /work。** 没有第三条命令;治理全局 roster 走"跟 agent-ops 聊"(大脑侧)。

## 1. 两种干活模式(正交于命令)

| | 本地(默认) | 看板(显式) |
|---|---|---|
| 触发 | `/team enable` 组好队 → **直接对话**(无命令) | `/work plan` |
| 机制 | 手原生委派给可见的角色 | 拆卡 → board → dispatcher → `/work` 领卡 |
| 特点 | 快 · 交互 · 单手 | 异步 · 多手 · 审计 · 回流大脑学习 |
| 代价 | 不经大脑(不学/不留痕) | 协调成本 |

**"看板只在跨边界时出现"**(card-sources §0)在此被**结构性变成默认**:本地干活无命令、上板要显式 `/work plan`。
跨边界(① 跨时间留着改天 ② 跨手派别人 ③ 跨视野要人看见)才值得付协调成本;单人·当场·一气呵成 → 别上板。

## 2. `/team` —— 队伍

| 用法 | 干什么 | 底层 |
|---|---|---|
| `/team` | 看团队树 + 资源(标 kind / 已开-未开 / 谁是 orchestrator) | `team_surface`/`team_roster` |
| `/team <问题>` | **只读咨询**:谁来干 / 结构 / 可行性 / 缺啥能力 / **为这任务该开什么**(推荐,不动手) | `team_surface` 描述路由 → team-consult;`equip.py` 当推荐引擎 |
| `/team discuss <议题>` | 多角色异步议事出纪要 | `team_discuss` → team-discuss(chair) |
| `/team enable <资源…>` | **开**:把资源 spec 暴露到可见位;**经 brain-mcp 写脑侧 squad**(按 slug)= 当场持久 + 跨 session/跨机自动恢复 | brain-mcp squad_set + adapter 物化 |
| `/team disable <资源…>` | **关**:脑侧 squad 去掉 + 本地从可见位移回库 | brain-mcp squad_set + adapter |

**读写分明**:`<问题>` 只读(含"该开什么"的推荐)· `enable/disable` 才写。没有 suggest —— 推荐归 consult、执行归 enable。

### enable/disable 的三条性质
1. **统一一对动词覆盖多 kind**:`profile` + `skill` + `mcp` + `plugin`,按 v2 注册表 `kind` 字段**自动投到对的可见位**。
   不在本面:`cli`(共享态二进制如 gh,一次装全手共用)、`toolset`(Hermes 原生、脑侧绑角色)。
2. **enable = 暴露 spec,执行交给手**:OC 只保证"手能看见这个资源",**怎么用(subagent 自动委派 / 读作上下文 / 手动调)由手与平台决定**——不锁死 CC subagent(守"执行层可换"使命)。"subagent" 只是 CC 的兑现方式;Codex 上"看见 profile"可能是 AGENTS.md 一条目,由各平台 adapter 决定。
3. **本地开关 = 零后台往返**:见 §4 物化。

## 3. `/work` —— 看板 / 卡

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
`/work` 干卡前对 assignee **JIT-enable**(库 → 可见位,纯本地)再 spawn;spawn 时**临场注入**:本卡 scope + "不碰 board(I/O 归 driver)" + suggest-not-create。
→ profile 文件本身 = **干净 spec**(无"卡"字样);card 收窄只在执行卡这条路径出现。

## 4. 物化:装全本地库 + 手侧本地开关

```
一次性静态装(apply.sh 跑少数几次)
   全部资源 spec → 本地"库"(CC=~/.claude/agents-library/ 等),默认全 disabled(不进可见位)

手侧本地开关(/team enable|disable;每次,零后台往返)
   库 ⇄ 平台可见位   纯本地文件操作,瞬时,不跑 LLM,不回 OC 后台

card 模式 JIT-enable
   /work 干卡前自动把 assignee 从库搬进可见位再 spawn
```

- **enabled 集 = 脑侧按 slug 存的 squad**(中心化,见 §4.1 + [per-project-home](per-project-home.md)),**不进 as-code `roster.yaml`**(roster = 队伍池子真相;squad = 这项目开了谁)。
- **平台中立**:每个 `bridge/<plat>/apply.sh` 实现一个原语 = "把 enabled 资源 spec 投到本平台可见位"。加 L2 平台 = 加一个 adapter(ADR 0007 ③物化),其他通用手白拿同套开关。

### 4.1 持久化/生命周期(中心化 + JIT,ADR 0039)

squad 持久化**复用每项目之家的中心化范式**(脑侧按 slug 存、手经 brain-mcp 取),因为执行手与脑**不一定同机**、项目**不一定是 git** —— 押在项目 git 的本地文件方案不成立。详见 [per-project-home](per-project-home.md)。

| | 存哪 | 生命周期 |
|---|---|---|
| **项目 squad(唯一真相)** | **脑侧** `hermes-home/projects/<slug>/squad.yaml`(随 hermes-home 自身 git 备份,不碰项目 git) | enable/disable 经 brain-mcp 写它 = 当场持久 + 任何手按同一 slug 都可见 |
| **手侧物化** | `~/.claude/…`(可弃) | SessionStart 读 `.oc/` 拿 slug → brain-mcp 拉 squad → 物化;每 session 可重建 |
| **JIT(/work 跑卡)** | 不落盘 | 临时借 assignee,用完即弃,不写 squad |

- **跨 session/换机恢复**:真相在脑、按 slug 一拉就回(中心化的 payoff);手侧落盘副本兜底,脑暂不可达也不裸奔。
- **写脑即持久 + 跨机可见**:故**删掉 `/team save`**(无"本地 vs 共享"两态)与押项目 git 的 `.oc/squad.yaml`(早期版,跨机/非 git 下作废)。
- **项目侧只留 `.oc/` slug 锚**(免 git);其余每项目资产(身份/记忆/squad)全在脑侧按 slug。
- **对齐最早设计**:system-model §two-projection-paths 的 skill 侧早用 `skills.disabled` 兑现"装全→默认 disabled→选择打开";本面把 profile 侧补齐同款,并把开关统一成 enable/disable。

## 5. 安全护栏
- **7 硬门 = 手的全局规则**(driver SOUL / 手 CLAUDE.md),本地 + 看板两模式都覆盖:merge/push 主干 · 删数据 · 花钱 · 对外发送 · 改凭证 · 民族语言法务 · 改运行栈上线 —— 撞门停手交回创始人,绝不自动执行。
- **单写者**:board 结构只大脑写;手只 `work_signal` 自陈,不直接 complete/改卡(ADR 0009/0010)。
- **点头门**:`/work plan` 落卡、`/team enable` 装资源 —— 默认建议、等创始人确认才真动手。

## 6. 边界与不变式(防漂移)
- 大脑 `team_api`/`work_api` 意图不随命令面改(命令是手侧消费层,glue-only)。
- 拆卡只活在 `/work`;`/team` 不再有编排入口。
- 推荐只活在 `/team <问题>`;`/team enable` 只吃具名资源(读写分明)。
- profile 文件保持纯 spec;card 收窄壳只在 `/work` spawn 注入。
- enabled 集(squad)真相在脑侧 `projects/<slug>/squad.yaml`(ADR 0039,brain-mcp 按 slug),不回写 as-code `roster.yaml`;手侧物化可弃;JIT 借的不写盘。

## 待补 / 证据
- 端到端:`/work plan` 单卡 + 完整各一、本地无卡委派 各跑通一次(ADR 0038 阶段 7)。
- 现状代码:`team/bridge/commands/{team,work}.md`(命令 spec)· `team/bridge/cc/apply.sh`(物化)· `brain-mcp/{team,work}_api.py`(意图)· `team/scripts/{equip,roster_v2}.py`。
