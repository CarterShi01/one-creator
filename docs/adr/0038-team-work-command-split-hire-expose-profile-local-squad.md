---
id: "0038"
title: "手侧两命令切分:/team(队伍)↔/work(看板/卡)· 拆卡迁入 /work plan(软分派/硬落卡)· 资源开关统一 enable/disable · 装全本地库 + 手侧本地开关"
status: accepted
date: 2026-06-22
deciders: [founder, architect]
tags: [team, work, command-boundary, enable-disable, local-mode, no-card, profile-projection, platform-neutral, glue-only, naming]
decision: "把手侧消费面收敛为两条命令,按对象切干净:/team=队伍(operate ON team),/work=看板/卡(operate WITH team);判据=队伍的事→/team、卡的事(含拆卡)→/work。① 拆卡/编排从 /team 整体迁入 /work plan:Opus 读自然语言【软分派】模式(一句话→单卡 park=旧 /track;目标→完整拆解,进任意 kanban-orchestrator 角色+两阶段路由+深度无限递归),但真落卡靠创始人点头的【硬门】team_commit;/work plan 头部带'看板只在跨边界时出现'纪律;cockpit-only。裸 /work 领卡(任何手)、/work <卡号> 干指定卡。② 手侧资源开关统一为 enable/disable:一个 toggle 覆盖 profile + skill + mcp + plugin(按资源 kind 自动投到对的可见位),取代分裂的 hire/unhire/equip/unequip;cli(共享态)与 toolset(Hermes 原生)不是手侧 toggle,不在本面。③ 推荐归 consult、执行归 enable:删独立 suggest 动词——/team <问题>(只读咨询,team-consult)本就答'该派给谁/缺啥能力','为这任务该开什么'的推荐归它,equip.py 最小子集引擎降为 consult 背后的算法;enable 只管真开关(写)。④ enable 的契约=把资源 spec 暴露到手能看见的位置,怎么执行交给手与平台(不锁 CC subagent);enable/disable 是平台中立原语,每个 bridge/<plat>/apply.sh 实现'投到本平台可见位'。⑤ 物化改为'一次性装进本地库(默认全 disabled)+ enable/disable 搬到可见位(零后台往返)';enabled 集(squad)的持久化由 **ADR 0039** 定 = 脑侧 `hermes-home/projects/<slug>/squad.yaml`(权威、按 slug、随 hermes-home git 备份)+ 项目侧 `.oc/` 免 git slug 锚 + 手经 brain-mcp 物化(扛跨机 + 非 git);不进 as-code `roster.yaml`;SessionStart 按 slug 自动恢复;/work 干卡前对 assignee 做 JIT-enable(临时、不落盘)。⑥ card-scoped 收窄壳从 profile 物化剥离→由 /work spawn 时注入,profile 文件回归纯 spec,7 硬门提为手的全局规则。⑦ roster 去 cto'唯一编排器'硬编码。全程只加不减:拆卡是搬家、enable/disable 是把旧 4 动词合并而非删能力、consult 吸收推荐;大脑 team_api/work_api 零改。"
why: "ADR 0037 确立'大脑=L2 手资源管理器、每个 /team 面对齐一个大脑 profile'后,手侧命令仍把【组队/管队】与【看板/卡】混在 /team 一个前门(拆卡/装备/议事/咨询同居),不合创始人'队伍 vs 卡是两件事'的日常心智;/work 又只会领卡、拆卡只能回 /team。设计推演中暴露五处需校正:(a) 把'拆卡'坍缩成'/work plan 调 cto'会抹掉 ADR 0034/0037 已立的'能拆卡=kanban-orchestrator 能力、非 cto 专属'——必须保留多编排器;(b) 把'拉角色到本地'绑死成 CC subagent=锁死执行层,违使命且对 Codex 等其他 L2 通用手不成立——应抽象为'暴露 spec、执行交给手';(c) 角色 subagent 现状每次 apply 全量铺 active(无开关)、回后台代价高,与最早设计'装全本地→默认 disabled→手侧选择打开'(system-model 两投影路径,skill 侧已用 skills.disabled 兑现)不一致,profile 侧缺同款本地开关;(d) profile 与 capability 底层是同一个'手侧资源开/关'机制,用 hire/unhire+equip/unequip 两套 metaphor 动词是给同一 toggle 起两名字,不如统一 enable/disable(还对齐 skills.disabled 命名、v2 注册表的 kind 字段可自动路由);(e) suggest 与 consult 在'为某需求推荐资源'上重叠——consult 本就答'派给谁/缺啥能力',suggest≈consult+enable,冗余。一次对齐:命令面按对象切、拆卡归到卡命令、执行层去锁定、本地库+开关补齐 profile、读(consult)写(enable)分明,且全程只加不减、大脑零改。"
design_refs: ["hand-installation", "capabilities", "collaboration", "work"]
superseded_by: null
depends_on: ["0034", "0037"]
related_to: ["0007", "0011", "0013", "0016", "0032", "0033", "0035", "0039"]
---

# 0038. 手侧两命令切分:/team(队伍)↔ /work(看板/卡)

> **一句话(Y-statement)**:在"ADR 0037 理顺大脑侧资源管理器与 /team 面对齐后,手侧命令仍把【组队/管队】和【看板/卡】混在 /team、/work 只会领卡不会拆卡"的 context 下,面对"命令面不按对象切 + 拆卡入口错位 + 资源开关分裂成两套 metaphor 动词 + suggest 与 consult 重叠 + profile 缺本地开关 + hire 被锁死成 subagent"的题,我们决定**把手侧收敛为两条命令(/team 队伍 ↔ /work 看板/卡),拆卡整体迁入 /work plan(软分派/硬落卡,保留多编排器/两阶段/递归/单卡 park),手侧资源开关统一为 enable/disable(覆盖 profile/skill/mcp/plugin、按 kind 自动投、执行交给平台不锁 subagent),物化改为装全本地库默认 disabled + 本地开关零后台往返,推荐归 consult 执行归 enable(删 suggest)**,放弃"/team 一个前门包揽四面 + /work plan 绑死 cto + hire/equip 四动词分裂 + suggest 独立 + 每次 apply 全量铺 active"的旧形态,以达成**命令面贴合日常心智 · 拆卡归位不丢多编排器 · 读写分明 · 执行层不被锁死 · 本地开关零后台往返**,接受**一次跨 apply.sh/命令 spec/roster/文档的收口成本**,且**只加不减**(拆卡搬家、四动词合并而非删能力、consult 吸收推荐,大脑 team_api/work_api 零改)。

## 心智模型(本 ADR 确立)

手侧只有两条命令,按"对象"切干净:
- **`/team` = 队伍**(operate ON the team):看团队、咨询、议事、开关手上的资源(角色 + 能力)。对象 = 队伍这个池子 + 你这只手的本地队。
- **`/work` = 看板/卡**(operate WITH the team):领卡执行、拆卡落板。对象 = 工作项(卡)。

**判据:队伍的事 → /team;看板卡的事(含拆卡)→ /work。**

两种干活模式正交于这两条命令:
- **本地(默认 · 无命令)**:`/team enable` 把要用的角色+能力开到手上 → 直接跟手对话 → 手原生委派给可见的角色。快、交互、单手、不经大脑(不学习/不审计)。
- **看板(显式)**:`/work plan` 拆卡 → board → dispatcher → `/work` 领卡执行。异步、多手、审计、回流大脑学习。

> "看板只在跨边界时出现"(card-sources.md §0)被这套**结构性地变成默认**:本地干活无命令、上板要显式 /work plan。比旧的"靠 /track 头部提醒"更强。

### 命令面总表

| 命令 | 含义 | 对象/资源 | 底层意图 | 可见面 |
|---|---|---|---|---|
| `/team` | 看团队树 + 资源(标 kind / 已开-未开 / 谁是 orchestrator) | profile + 能力 | `team_surface`/`team_roster` | cc(+future) |
| `/team <问题>` | **只读咨询**:谁来干 / 团队结构 / 可行性 / 缺啥能力 / **为这任务该开什么**(推荐,不动手) | profile + 能力 | `team_surface`(描述路由)→ team-consult;`equip.py` 当推荐引擎 | cc |
| `/team discuss <议题>` | 多角色异步议事出纪要 | profile(借身份) | `team_discuss` → team-discuss(chair) | cockpit |
| `/team enable <资源…>` | **开**:把资源 spec 暴露到本地手可见位(profile/skill/mcp/plugin,按 kind 自动投) | profile/skill/mcp/plugin | adapter 原语:库 → 可见位 | cc(+future) |
| `/team disable <资源…>` | **关**:从可见位移回库 + 脑侧 squad 去掉 | 同上 | brain-mcp squad_set + adapter | cc(+future) |
| `/work` | 工作台 + 领下一张 ready 卡执行 | 卡 | `work_next`/`work_context`/`work_signal` | cc(任何手) |
| `/work plan [<orchestrator>] <目标>` | 拆卡,**软分派**按输入缩放:一句话→单卡 park(=旧 /track);目标→完整拆解(进任意 kanban-orchestrator 角色 → 两阶段路由 → 递归);**硬门** = 点头才 team_commit;头部带"先问要不要上板"纪律 | 卡 | `team_surface` + `team_commit` | **cockpit-only** |
| `/work <卡号>` | 干指定的某张卡 | 卡 | `work_*` | cc(任何手) |
| (无命令) | 本地干活 = enable 组好队后直接对话,手原生委派 | profile | 手/平台自决 | cc |
| (跟 agent-ops 聊) | 永久改全局 roster(加/改/合/下线角色与能力) | 全资源 | as-code + agent-ops | 大脑 |

## 决策细节

### 1. 拆卡/编排:`/team <profile>` → `/work plan`(搬家,非删除;软分派/硬落卡)
ADR 0037 把编排面命名 `/team <profile>`;本 ADR 把它**整体迁入 `/work`**(产物是看板卡,归"卡"命令)。逐项接住:
- **软分派(选模式 = Opus 读自然语言)**:一句话 → **单卡 park**(=旧 /track,跳过编排机器);目标 → **完整拆解**。延续 `/track→/team` 已立的合并先例(ebbc686→943a613:一个命令按输入缩放仪式)。
- **硬落卡(真写 = 点头门)**:`team_surface`/`team_commit` 是 `is_orchestrator()` 闸的 cockpit 意图;无论软分派选了哪种模式,**真落卡永远等创始人显式点头**才 `team_commit`(单写者,ADR 0009)。→ 软分派只决定草案长什么样,选错当场看得见、可改,没点头前 board 上什么都没发生。
- **多编排器**:进**任意持 `kanban-orchestrator` 能力的角色**(`roster_resolver.role_view.is_orchestrator`),**非 cto 专属**;不写死角色名,路由面是同一份 `description`(与咨询、原生 decompose 同源)。可选 `[<orchestrator>]` 显式点名当硬逃生舱。
- **大团队两阶段路由**:先选 division → `team_surface(scope="division ~ <部门>")` 部门内拆(奔 100+,1-of-100 → 1-of-12 + 1-of-7)。内部机制,非用户模式,按规模自动触发。
- **深度无限递归**:`/work plan <子orchestrator> <子目标>` 可往下,子树落同板(Hermes 看板 orchestrator 链)。
- **边界纪律**:头部带 card-sources.md §0"先问:这要不要上板?"(单人·当场·一气呵成 → 不上板;跨时间/跨手/跨视野才上板)。
- **cockpit-only**:`/work plan` 在 founder 座舱(:8932)跑;打工手(:8930)跑得到干净"不在本面"。裸 `/work` 领卡两面都可。

### 2. 手侧资源开关统一 enable/disable
profile 与 capability 底层是同一个"手侧资源 开/关"机制,合并成一对动词:
- **`/team enable <资源…>` / `/team disable <资源…>`** —— 一个 toggle 覆盖 **profile + skill + mcp + plugin**;按 v2 注册表的 `kind` 字段**自动投到对的可见位**(profile=角色可见位、skill/mcp/plugin=能力位)。取代分裂的 hire/unhire/equip/unequip(只是同一 toggle 的 kind-specific 名字)。对齐现成 `skills.disabled` 命名。
- **不在本面的 kind**:`cli`(如 gh,共享态二进制,一次装全手共用,非 per-hand)、`toolset`(Hermes 原生、绑角色、脑侧)→ 不是手侧 toggle,enable/disable 不管。
- **歧义消解**(若做"enable <任务>"智能模式):全部参数命中注册表资源名 = 显式开;否则当任务 → 走 consult 推荐再开。**默认不做该糖**,保持 enable 只吃具名资源、读写分明。

### 3. 推荐归 consult、执行归 enable(删 suggest)
- `/team <问题>`(consult,team-consult)= **只读问诊**:答关于团队的任何问题,**含"为这任务该开哪些角色+能力"的推荐**,不改状态。
- `/team enable/disable` = **唯一的状态变更动词**。
- 不设独立 `suggest`:它 ≈ consult(推荐)+ enable(执行),冗余。`equip.py` 的"最小能力子集"推荐逻辑**不丢**——降为 **consult 背后算"该开什么"的引擎**(team-consult 调它),不再单独占动词。
- 日常流:`/team 我要做X该配什么`(consult 推荐"开 dev qa playwright")→ `/team enable dev qa playwright`。

### 4. enable = 暴露资源 spec,执行交给手与平台(不锁 subagent)
- **OC 契约只一句**:`enable <资源>` = 把该资源的 spec 暴露到"手能看见"的位置。看见之后**怎么执行不由 OC 规定**——CC 可当 subagent 自动委派、可当上下文读、可手动调。
- **"subagent" 是 CC 的兑现方式,不是 OC 概念**:CC 看见带工具+SOUL 的角色的原生方式恰好是 `~/.claude/agents/`(于是自动委派);Codex 上"看见 profile"可能是 `AGENTS.md` 一条目——由各平台 adapter 决定。这正是"不止 CC、其他 L2 通用手一样"落在 adapter 层的意义,守住使命"执行层随时可换"。
- **平台中立原语**:每个 `bridge/<plat>/apply.sh` 实现一个原语 = "把 enabled 资源 spec 物化到本平台可见位";CC=agents//skills//.mcp、Codex=AGENTS.md/…。加一个 L2 平台 = 加一个 adapter,不碰别处(ADR 0007 ③物化)。

### 5. 物化:装全本地库(默认 disabled)+ 手侧本地开关(零后台往返)
对齐最早设计(system-model 两投影路径,skill 侧已用 `skills.disabled` 兑现),profile 侧补齐同款:
- **一次性静态装**:apply.sh 把**全部资源 spec 物化进本地"库"**(CC=`~/.claude/agents-library/` 等),**默认全 disabled**(不进可见位)。
- **手侧本地开关**:`/team enable|disable` = 库 ↔ 可见位的**纯本地文件操作**,瞬时、不跑 LLM、**不回 OC 后台跑命令行**(纠正"每次 apply 全量铺 active"的高代价)。
- **card 模式 JIT-enable**:`/work` 干卡前对 assignee 做 JIT-enable(库 → 可见位,仍纯本地),再 spawn。→ 本地模式 = 你手动开的小队;card 模式 = 按卡自动开 assignee,互不打架。

#### 5.1 持久化/生命周期 → 见 **ADR 0039**(中心化,扛跨机 + 非 git)
enabled 集的持久性单独由 **ADR 0039** 定:因执行手与脑**不一定同机**、项目**不一定是 git**,押项目 git 的本地 `.oc/squad.yaml`(本节早期版)**作废**。最终方案 = **脑侧 `hermes-home/projects/<slug>/squad.yaml`(权威,随 hermes-home git 备份)+ 项目侧 `.oc/` 免 git slug 锚 + 手经 brain-mcp 按 slug 物化**;`/team enable/disable` 经 brain-mcp 写脑侧 squad = 当场持久 + 跨机可见(故无 `/team save`)。session 断/换机按 slug 拉回,手侧落盘副本兜底。详见 [per-project-home](../design/per-project-home.md) + ADR 0039。

- **card 模式 JIT-enable** 不变(临时、不写 squad)。

### 6. card 收窄壳从 profile 剥离 → /work spawn 时注入
- **enable 出来的 profile 文件 = 干净 spec**(SOUL + 描述 + 工具),**无"卡"字样**(去掉 apply.sh 现有的 card-scoped PREAMBLE)。
- **`/work` 跑卡时**临场注入收窄壳:本卡 scope + "不碰 board(I/O 归 driver)" + suggest-not-create。
- **7 硬门提为手的全局规则**(driver SOUL / 手 CLAUDE.md),**两种模式都覆盖**——本地干活同样不许越 7 门。不再靠每个 profile 的 preamble 兜底。

### 7. roster 去 cto "唯一" 硬编码
cto descriptor 的"**唯一**建卡派活的编排器,别的角色都不拆卡"改为"通用/默认编排器(持 kanban-orchestrator 能力;领域编排器可在各自域内拆卡)"。机制本按能力判(`is_orchestrator`),这是去文案硬编码;要真有领域编排器,给某角色 `bind: {skill: kanban-orchestrator}` 即可,零改命令。

## 边界钉死(防回归 / 防越界)
- **大脑层不动**:`team_api.py` / `work_api.py` 的意图、签名、persona 闸全不改。本 ADR 是**纯手侧命令层 + 物化层**重组(glue-only)。`team_surface` 是 /team 咨询和 /work 拆卡**共用**的只读意图,不"搬走"。
- **拆卡是搬家不是删**:`/team` 失去编排入口 = 迁到 `/work plan`,五项子能力(多编排器/两阶段/递归/单卡 park/边界纪律)逐项接住。
- **enable/disable 是合并不是删能力**:hire/unhire/equip(装)/unequip 的开关能力全在,只是收成一对动词;equip 的推荐引擎归 consult。
- **enable 不规定执行**:OC 只保证"可见",不保证"以 subagent 跑";任何把 enable 重新绑死某平台机制的实现都违本 ADR。
- **收窄壳不进 profile**:profile 文件保持纯 spec;card scope/board 禁令只在 /work spawn 注入。
- **enabled 集不进 roster**:squad 真相在脑侧 `projects/<slug>/squad.yaml`(ADR 0039,brain-mcp 按 slug 读写),**不回写 as-code `roster.yaml`**(roster 是"队伍池子的真相",squad 是"这项目开了谁");JIT 借的角色不写盘。
- **软分派不绕硬门**:/work plan 的模式判断不得绕过"出草案→点头→才 commit";不给看草案就落卡 = 违本 ADR。

## 只加不减(逐项对账)
| 现有能力 | 去向 | 是否保留 |
|---|---|---|
| /team 看团队 / 咨询 / 议事 | 留 /team(咨询吸收"该开什么"推荐) | ✅ |
| /team 拆卡(多编排器/两阶段/递归) | → /work plan(完整模式) | ✅(搬家) |
| /track 轻量单卡 park + 边界纪律 | → /work plan(单卡模式 + 头部纪律) | ✅(搬家) |
| /team <leaf> 以角色干活/咨询 | → enable + 本地对话 | ✅(升级) |
| /team equip(装能力)/ unequip | → /team enable/disable(统一) | ✅(合并) |
| /team hire/unhire(原设计) | → /team enable/disable(统一) | ✅(合并) |
| /team suggest(原设计) | → /team <问题> consult 推荐 + enable | ✅(吸收,删动词) |
| /work 领卡执行 | 留 /work(+spawn 注入收窄壳 + JIT-enable) | ✅(行为等价) |
| 角色 subagent 全量物化 | → 装本地库 + 手侧 enable | ✅(改按需开) |
| 大脑 team_api/work_api | 零改 | ✅ |
| **新增** | /work plan(单卡+完整)、本地无卡模式、enable/disable 统一开关、本地库零后台开关 | ➕ |

## 落地阶段(每步可独立验,迁移期零回归优先)
1. **roster.yaml 去 cto "唯一"**(改文案 → `gen-team.sh` 重生成 → selftest 路由恒等)。
2. **apply.sh:装本地库 + enabled 集物化可见位**;**迁移期默认 = 全 enabled(等于现行为,零回归)**,稳定后切默认 disabled。profile 文件**去 card PREAMBLE**(回归纯 spec)。
3. **enable/disable 本地原语**(平台中立:库 ↔ 可见位,按 kind 投)+ 各平台 adapter 实现。
4. **work.md**:加 `/work plan`(整段从 team.md §C 迁入,软分派/硬落卡 + 边界纪律)+ 跑卡 **JIT-enable assignee + spawn 注入收窄壳**。
5. **team.md**:删 §C 编排段、删 /track 并入说明、删 equip 旧动词;加 `/team enable/disable`、consult 吸收"该开什么"推荐;**修文档漂移**(team_surface 已不返回 native `kanban_decompose` system_prompt,ADR 0033——路由 = 描述本身)。
6. **手全局规则**:7 硬门提到 driver SOUL / 手 CLAUDE.md。
7. **README + command-surface.md + 本 ADR 收口**;`/work plan`(单卡 + 完整各一)+ 本地无卡委派 端到端各验一次。

## 证据(file:line)
- `team/bridge/commands/team.md` §A–F:现 /team 五面(看/咨询/编排/equip/议事),§C 含两阶段路由 + 递归 + /track 并入。
- `team/bridge/commands/work.md`:现 /work 仅领卡执行,明示"编排/路由/建卡归 Hermes"。
- `team/bridge/cc/apply.sh:45-83`:全量物化所有 `hand!=none` 角色 agent + card-scoped PREAMBLE(本 ADR §5/§6 改这里)。
- `team/scripts/equip.py`:能力推荐引擎(本 ADR §3 降为 consult 后端)。
- `team/scripts/roster_resolver.py:318`:`is_orchestrator = "kanban-orchestrator" in skills`(能力决定,非角色)。
- `team/core/roster.yaml:50`:cto descriptor "唯一…别的角色都不拆卡"(本 ADR §7 改这里)。
- `brain-mcp/team_api.py` / `work_api.py`:两纵切意图 + `is_orchestrator()` 闸(本 ADR **不改**)。
- `brain-mcp/team_api.py team_surface` docstring:ADR 0033 已删 native prompt 返回(team.md 漂移源)。
- `docs/design/2-interfaces/interfaces.md:87`:两条投影路径——本 ADR 给 profile 侧补"装全 disabled + 本地开关"。
- `docs/design/card-sources.md §0`:"看板只在跨边界时出现"纪律(本 ADR §1 搬进 /work plan 头部 + 结构化为默认)。
