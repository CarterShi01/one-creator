---
doc: design
title: "资源模型 — 底座/资源/profile 三层 · profile 自包含分发 · 两使用模式(A严/B松)"
canon: resource-model
status: current
adrs: ["0113", "0112", "0110", "0047", "0048", "0034", "0036", "0044", "0024", "0051", "0052", "0053", "0060", "0077"]
last_reconciled: "2026-08-12"
---

> 📌 **命名换算(ADR 0099,2026-08-08)**:本章旧称的统一资源注册表 `resources.yaml` 已从 team 搬出、升级为**全局能力目录** `team/core/catalog.yaml`(122 条);schema 同步为 `team/core/catalog.schema.json`。语义一字未改 —— Team 从此只留 role/profile/binding。
>
> **执行边界校正(ADR 0112):**本章 §10.5 对 Hermes auto-decompose/Kanban 的说明仅作历史证据。
> 当前 Card/DAG 在 Backlog,lease/run event 在 `oc.db`;`kanban-orchestrator` 只是兼容能力名,
> 不表示 Hermes 仍有执行 authority。

# 资源模型(底座 / 资源 / profile · 自包含分发 · 两模式)

> **本章 = OC 资源抽象的单一真相源。** 回答四个基础问题:① 1.5 公民(skill/mcp/plugin/workflow)与 profile 的
> 包含关系;② 什么东西不是资源(底座);③ profile 是不是分发的基本单元;④ 严格约束到底该施加在哪。
> 抽象骨架(节点/硬轴/selector/A2A)仍见 [`team-meta-model.md`](team-meta-model.md);本章是其上"资源怎么分层、怎么分发、什么时候严"的精化。
> 决策档:ADR 0047(三层 + 自包含分发)· 0048(两模式 + 严格度随自治)。

## 0. 一页结论

> **术语边界(ADR 0077):**本文的“资源”专指 **Team 能力域内部**可 bind/分发的
> skill/mcp/plugin 等 capability citizen,不是 Goal/Project/Task/Team/Infra 五个管理域的总称。
> Task 不是 `team/core/catalog.yaml` 的新 kind;Task 通过 `assignedAgentRef` 消费 Team 能力,通过
> `backendRef` 消费 Infra provider。Brain MCP 在本文镜头中是共享 substrate,在全系统结构镜头中
> 同时是 Central Control Kernel——两个判断分属不同维度,不冲突。

- **三层**:`底座(substrate)` ▷ `资源(citizens)` ▷ `profile`。底座是普遍前提(不被管理),资源 per-profile 可变(被 bind/squad),profile 是携带资源的 agent。
- **资源两族**:`内容件`(skill/plugin/workflow/rules,**拷进 profile**)+ `服务件`(leaf mcp 等,**profile 持指针**)。
- **profile = 路由 + 分发 + 原子供给的统一基本单元**:它**自包含其资源声明全集**(内容件嵌入 + 服务件指针),引用中心 DRY 源、依赖共享底座 —— 但运行所需的"知识"对 profile 完全自足。**1.5 公民从不 profile-less 持久存在。**
- **严格度随自治度**(关键):**Mode A**(系统驱动·自动化·系统闭环)→ **严**(profile 自包含 + 路由绑分发,roster 真相);**Mode B**(人驱动·手工开发 + 团队增强·人闭环)→ **松**(ad-hoc 独立 enable 一等公民,squad/本地真相)。两模式经 **squad↔roster** 天然隔离,**P6/learn-promote** 是唯一有门的 B→A 上匝道。

## 1. 三层:底座 / 资源 / profile

判据是一条**二分**(不是编号):**普遍前提(底座)vs per-profile 可变(资源)**。

| 层 | 是什么 | 例 | 被管理? | 与 profile |
|---|---|---|---|---|
| **底座 substrate** | 普遍前提:"成为一只 OC 手"的条件,不绑也永远在,起一次给所有人 | **brain-mcp**(控制面)· **agentgateway**(聚合点)· **引擎二进制**(claude/codex/gh)· **db** · **引擎原生 toolset** | ❌ 不进 roster、不 `/team enable`、不分发 | 被依赖,不被包含 |
| **资源 citizens** | per-profile 变:绑/不绑、开/不开 | 内容件:skill/plugin/workflow/rules · 服务件:leaf mcp(a-browser/lark/notion) | ✅ bind / squad / 分发 | 内容件含进、服务件指针进 |
| **profile** | 携带资源的 agent(人格 + 资源声明) | roster 角色 | 是被管理的单元 | — |

**钉死的两点:**
- **"必须通用存在"的 ≠ 资源,是底座。** brain-mcp/gateway/引擎/db/toolset 不是某级"公民"——叫"公民"会误导(公民=被管理被分发)。它们是**底座**:不绑、不分发、起一次。
- **gateway 是底座,但它背后的 leaf MCP 是资源。** 聚合点(共享)归底座;被 profile 绑的 leaf 子集(可选)归资源(服务件)。

## 2. 资源两族:内容件 vs 服务件

> ★**本节 = "物化两性质"的术语词库**(2026-07-04 重构定):同一区分在姊妹篇有别名——
> [`team-paradigm.md`](team-paradigm.md) §2 的「标准件/个性化」按*标准化程度*切、
> [`team-core-protocol.md`](team-core-protocol.md) §3.4.2 的「内容搬运/指针握手」按*物化机制*切;
> 三者视角不同但指同一根区分,**命名以本节为准,姊妹篇留指针不另造词**。

延续 [`team-paradigm.md`](team-paradigm.md) §2 的 `标准件物化 vs 声明式共享` 轴,从"包含关系"再投影一次:

| 族 | 本质 | 与 profile 的包含 | 分发 | 判据(数据里就有) |
|---|---|---|---|---|
| **内容件** | 内容/prompt-ware/文件/bundle | **被包含**(拷进 profile) | 随 profile,从不单独 | `team/core/catalog.yaml` 无 transport/endpoint |
| **服务件** | 共享运行服务(端点/进程/二进制) | **不被包含**,profile 持**指针** | 服务独立部署(infra),profile 带指针 | 有 `transport`/`endpoint`/`invoke:tool` |

> **两种"共享"必须分开**:① superpowers 绑给多 profile、**各含一份** = 共享-by-绑定(内容件,包含);② brain-mcp/a-browser 被 N profile 连**同一实例** = 共享-by-运行实例(服务件/底座,不含)。"被多 profile 用" ≠ "不被包含"。

## 3. profile = 自包含的分发基本单元

| 维度 | profile 完整包含 | profile 刻意【不】含(且都对) |
|---|---|---|
| 内容件 | 内容本体嵌入 | — |
| 服务件 | 指针/配置列入 | 运行实例(底座,共享) |
| 源定义 | — | 中心 DRY 源 `team/core/catalog.yaml`(定义一次、被引用,不每 profile 复制定义) |
| 结果 | **自描述、自足、可移植**(= A2A AgentCard 本质):运行所需的"知识"完全在 profile 内 | 不重复源、不重复运行实例 |

- **源 vs 分发别混**:`team/core/catalog.yaml`=源(DRY,superpowers 定义只一份);`gen-profiles/install-team`=分发(把 profile 的 **resolve 后声明**物化进它)。"profile 为分发单元" **≠** 取消注册表。
- **业界一致**:A2A AgentCard / CrewAI Agent / Letta / OpenAI Assistant —— agent 都是自包含 tool/skill 声明的单元;**没有谁把"agent 的能力声明"独立于 agent 分发**。独立分发的是**底座**与**源**,不是能力声明。

## 4. gateway 的 per-profile 工具收窄(底座/资源 二分的必然)

这里有**两个不同的"面"**,MCP description 在第二个:

| 面 | 暴露 | 谁消费 | MCP desc 在? |
|---|---|---|---|
| **团队路由面**(profile 路由) | 角色 name+description | cto/Opus 拆卡 | ❌ profile 粒度,不暴露 MCP |
| **工具面**(LLM tool-list) | 这只手连到的 MCP 工具+desc | LLM 选 tool | ✅ MCP desc 在此(给模型选工具,不给 cto 选角色) |

**问题**:gateway 单端点 = 默认把背后所有 leaf 工具暴露给每个 client → 撞 l2-platforms 约束④「工具铺平即退化」。分离端点时代靠 `gen-profiles` 写 profile 的 `mcp_servers`(只它 bind 的)收窄;上 gateway 后这层收窄**若不补就丢**。

**解(业界一致)**:gateway 按 **profile 的 bound leaf 子集** 给每个 profile/手一个**过滤视图**(virtual server / token scope / namespace)。聚合 + per-consumer 过滤,不是全暴露。= 把"靠 bind 收窄"从 client config 搬进 gateway policy。**gateway(底座)负责把 profile 持的 leaf 子集指针,兑现成一个收窄工具视图。**

**落地(ADR 0060)**:此前只做到「设计闭合」——`gen-profiles` 把 http leaf 的**原始 upstream URL** 写进手 config,手绕过网关直连。ADR 0060 补上缺的物化步:`gen-profiles` 对 `GATEWAY_ROUTED` 名单内的 http leaf,把手侧 URL 改写成 per-profile 网关路由 `http://agentgateway:3000/<profile>/mcp`(N→1 聚合 + 收窄搬进 gateway policy + 凭证集中 + 进 ADR 0059 用量账本);stdio/底座 MCP 不受影响、仍直连。**已 live**:lark(24)+ playwright(frontend 经 authz=12=**声明 allow-list 首次运行期强制**/qa=23)+ context7(迁官方远程端点,2 工具,7 工程角色)。**CC 手供给层 = install-team 5d**(additive merge 管 `.claude.json` mcpServers,只动 bound http leaf、保手调项;此前 CC 侧 MCP 定义从未被物化管过)。**命名纪律(实证)**:多 target 一条路由=agentgateway 强制 `<target>_` 工具名前缀=键漂移 → 路由永远单 target;单 leaf → `/<profile>`,≥2 → `/<profile>/<leaf>`;规则真相源 `rres.gateway_route_path`,三生成器同源,CI 双门(selftest + config `--check` 漂移红)。非 profile 契约路由(如 workflow 消费的 `/cto`)= `static-routes.yaml` sidecar(手编 config 会被重生成冲掉,已踩)。余量:stdio 供给(--project 注入)独立决策;github/notion 待凭证(拍板不迁);codex 同构可复用,待真上线+网关 tailnet 暴露(ACL 门)。

## 5. 两使用模式:严格度随"谁来闭环"

严格不是 OC 的偏好,是**自动化的硬要求**——环靠谁闭,决定能多松。

| | **Mode A · 自闭环自动化** | **Mode B · 人手工 + 团队增强** |
|---|---|---|
| 谁驱动 | 系统(cto 路由 → spawn worker) | 人(在 CC/Codex 里手工开发) |
| 谁闭"路由→环境就绪"环 | **系统**(没人在中间) | **人**(随手 enable 缺的) |
| 故约束 | **严**:profile 自包含 · 路由⟹环境就绪 · 绑定自闭 | **松**:ad-hoc 独立 enable = **一等公民** |
| 团队是 | 编排主体 | **增强项**(咨询/推荐,可不用) |
| 真相在 | **roster**(as-code,全局) | **squad / 本地**(per-project,人 toggle) |
| 目标 | 完全自动化 | 人被 OC 增强,本质仍人手工 |

- **§3 的"profile 自包含 + 路由绑分发"严格不变式,作用域 = Mode A**,不是普世。
- **Mode B 的 ad-hoc 是一等公民、不是临时实验**:人正常工作方式;promote(P6)是**可选上匝道**,非义务。
- **通用于所有 L2**:任何手都能跑两模式(被路由 spawn=A / 人在里面手工+/team 增强=B)。Codex 同(squad=装 enabled .toml、无 live 门,机制不同,二分一样)。

## 6. squad ↔ roster 边界 + B→A 上匝道

两模式不是新机器——**就是 squad 和 roster 的分界**:

```
Mode A 真相 = roster(as-code · 全局 · 严):profile 自包含 · bind · 路由⟹provision · 自闭环
        ↑  P6 / learn-promote(唯一·有门的 B→A 上匝道)
Mode B 运行态 = squad / 本地(per-project · 人 toggle · 松):ad-hoc enable 一等公民
```

| | roster | squad / 本地 |
|---|---|---|
| 模式 | A(严·自动化真相) | B(松·人手工运行态) |
| 粒度 | profile 自包含、绑定 | 四槽各自 toggle(细粒度,对人手工恰当) |
| 改它 | as-code PR + 部署 | live、即时、ad-hoc |
| 污染 | B 进不来(除非过门) | 自由试 |
| 桥 | ← **P6/learn-promote(有门)** ← | → 想自动化才上匝道 → |

> **关键纠偏**:squad-vs-roster 把 profile/skill 拆成独立槽,以前当"断点",**其实是两模式的边界=特性**。B 模式人手工细粒度 toggle 对;A 模式严格(profile 自包含、路由带环境)作用在 roster+dispatch 侧。两者经 P6 这道门单向流(B→A),天然隔离不互污染。

## 7. 不变式 / 红线

- **1.5 公民不得 profile-less 持久存在**:任何持久 skill/plugin/workflow 必经 binding 归属某 profile(具体角色 / base profile / 宽绑);roster 是其存在的唯一完整真相。ad-hoc 独立引入仅 Mode B **运行态**容许,持久化必经 P6 入 profile。
- **模型按理想 per-profile 定,执行层 best-effort**:如 CC plugin 物理用户级全局(anthropics/claude-code#15071 隔离 bug)——模型层 profile-bound 干净,执行层物理松绑 honest 标注,**别为迁就 CC 当前的松把模型也定松**。
- **底座不进 roster**:brain-mcp/gateway/引擎/db/toolset 起一次共享,不 enable、不分发。
- **gateway 必须 per-consumer 收窄**(profile bound leaf 子集),不全暴露。
- **Mode A 严 / Mode B 松**,经 squad↔roster + P6 隔离。

## 8. 收口:模型焊死后,核心抽象工作收敛成一件

| 层 | 状态 | 还需持续设计? |
|---|---|---|
| 底座 | 固定(平台/部署,起一次) | ❌ 加平台才动(infra,非抽象) |
| 资源 | 必属于 profile(E5 机制保证不飘) | ❌ kind/两族已定 |
| **profile 架构** | **唯一可变设计自由度** | ✅ **核心抽象工作** |

**底座固定 + 资源不飘 + profile 自包含 = 只剩一个自由度:怎么切 profile。** 这就是创始人的持续核心抽象工作,**全归 team-ops(度量:混淆矩阵/路由准确率/STEWARDSHIP)+ team-builder(执行:搜/评/写/装/合并/下线 role)**。

**不是"越拆越细",是"在对的关节切"**(team-roster §194 三铁律:角色多≠好、瓶颈是设计重叠不是措辞、先合并混淆角色;实测盲拆降准确率 80→75):真专精→拆 · 重叠混淆→**合** · 路由拥挤域→插中间 orchestrator(按实测,不普遍加层)。**方向标准 = 路由准确率 + 混淆矩阵,不是"细"本身。**

> 一句话:资源模型(本章 + E5 机制)是**一次性结构决策**;焊死后,持续抽象工作 = 按路由准确率/混淆矩阵把 profile 切在对的关节(拆/合/插中层),team-ops 度量、team-builder 落地。

## 9. 文件级同心圈:core(元素定义)vs 非 core(派生/动作/过程/运行态)

抽象焊死后,文件级也按"是不是第一性元素定义"分层。**判据**:`core` 只放**元素定义**(名词:有哪些能力 / 有哪些角色);**派生 / 动作 / 过程 / 运行态一律不进 core**(它们能从 core 推导,或是另一种关注点)。

| 圈 | 文件 | 类别 | 是否 core |
|---|---|---|---|
| **内核** | `team/core/catalog.yaml`(+schema) | 元素:有哪些能力 | ✅ **core**(你手写)|
| **内核** | `team/core/roster.yaml`(+schema) | 元素:有哪些角色 + 配装 | ✅ **core**(你手写)|
| 编译态 | `team/materialize/model/manifest.schema.json` | **派生**:roster→编译 IR(机器算)| ❌ 非 core(管线)|
| 适配 | `team/core/hands.yaml`(原 engines)| **元素+投影矩阵**:有哪些手 + capability-matrix | ✅ **core**(落地裁决:hands 键是 hand 硬轴的对齐真相源,归 core;原设计判非 core,2026-07 迁移时修正)|
| 横切 | ~~hooks.yaml~~ **已退役**:hook 声明升 `kind:hook` 进 `team/core/catalog.yaml`,impl 住 `materialize/compile/cc/hooks/` | **动作**:某时刻自动注入 | 声明 ✅ core(随 team/core/catalog.yaml)/ impl ❌ |
| 运行态 | Storage `project.squad` | **状态**:项目现场启用子集 | ❌ 非 core(不在声明 repo)|

- **第一性结论**:有 3 只手 + 多项目 + 横切纪律,上述 6 类概念一个都删不掉;能改进的是**命名 + "core 源码 vs 管线"的分层**,不是删结构。
- **心智模型**:core = 源码;manifest = 编译器 IR;hands = 后端代码生成器;hooks = 全局 lint;squad = 运行期加载哪些模块。**创始人只需记"源码 = `team/core/` 一个目录(roster/resources/hands/labels 四件+roles/skills/commands)",其余是编译器。**
- 详见 [`team/core/README.md`](../../team/core/README.md)。

## 10. 资源 kind 收敛 + 拆卡是实例级能力(2026-06-25 定稿)

把"资源 kind"收敛到**只有真·分发资源**,引擎原生/底座/调度/系统能力各归其位。判据:**这个东西是"从生态获取来、per-profile 分发"的吗?** 是 → kind;否 → 别塞进资源注册表。

### 10.1 kind 只剩三个:`skill / mcp / cc-plugin`

| 原 kind | 去向 | 为什么 |
|---|---|---|
| `skill` | **保留**(标准件·内容) | 跨 L2 SKILL.md,per-profile 分发 |
| `mcp` | **保留**(标准件·服务,含 stdio 本地 / http 服务) | MCP 协议,per-profile 绑 + gateway 收窄 |
| `cc-plugin` | **保留**(个性化·CC) | CC 专属 bundle,per-profile 装 |
| `toolset` | **删** | = 引擎原生工具面(Hermes profile toolsets / CC `tools:` 白名单),不是获取来的资源;见 §10.2 |
| `cli` | **删**(已落 2026-06-24) | = 底座二进制(gh / 扫描器),按名直接调,不绑角色/不进 gateway |

### 10.2 引擎原生工具(原 `toolset`)= 引擎默认,不进资源注册表

官方依据:Hermes `model_tools.get_tool_definitions`(`vendor/hermes-agent/model_tools.py`)—— **不写 `enabled_toolsets` → 默认全部 toolset**(规则#3);写 `disabled_toolsets` → 全部减 disabled(规则#2)。CC(`code.claude.com/docs/.../sub-agents`)—— subagent **省略 `tools:` 即继承全部内置**,原生工具是 harness 自带、无需注册。

→ 所以 OC **不声明 `toolset` 资源、不在 roster 绑 toolset**:
- **执行角色**:不 emit `toolsets:` → 引擎默认全开;`disabled_toolsets`(profile 字段,引擎原生命名,passthrough)保留作"减法旋钮"。
- **CC 侧**:`tool-policy.yaml` → subagent `tools:` 白名单收窄(原生工具,非资源)。
- 引擎工具是 **per-hand 引擎面**,不是跨生态分发的资源,故不在 `team/core/catalog.yaml`。

### 10.3 OC 自建系统能力 = `mcp` + `tags: [system]`(不新增 kind)

OC 自己造的系统模块能力(team-ops 流水线、oc-workflows、未来 notebook/adr/org 模块内部),**暴露给 LLM profile 当工具用的唯一正路就是 MCP**(typed、可发现、tool-use 路由)。本质区别不是"本地 vs 部署服务"——**MCP 有 stdio(本地子进程,如 team-ops)和 http(部署服务,如 lark)两种 transport**,都是 mcp。
- OC 自建系统 mcp(team-ops / oc-workflows)打 **`labels.tags: [system]`** 标系统内;外部借来的(lark/notion/playwright/a-*)不标。
- **`tags` vs `label` 键**:tags = labels 里的自由字符串数组(无 key、当前 selector 查不了、纯分组);label 键 = 有名坐标(`kind`/`hand`/`project`/`division`,硬轴驱动 resolve)。`system` 用 tag 足够(只需"知道它是系统内的");将来要 selector 强搜再升 label 键 `origin`。
- 模型:**OC 一级系统模块 = 一个 LLM profile + 它的系统 mcp(tags:system)**。team-ops = team-builder profile + team-ops mcp;notebook/adr 模块照此复制。

### 10.4 workflow 非 kind;cron = 触发器

OC workflow 是**数据**(`workflows/*.yaml`),对 LLM 的暴露面经 mcp(tags:system)。**workflow 不是资源 kind**(`RESOURCE_KINDS` 本就不含它)。**cron** 是 workflow 的另一触发器(`--no-agent --script`),非资源。一条 workflow 可两路触发:LLM 调工具 / cron 定时。

#### 10.4.1 ★workflow 的两个对称面:跑(消费)vs 管(建设)★(2026-06-25 定稿)

workflow 跟 team 一样有**消费侧**和**建设侧**两个对称面,各自一个 `LLM profile + 系统 mcp`(§10.3 模型),互不污染:

| | 跑(消费) | 管(建设) |
|---|---|---|
| profile | **info-interaction-officer** | **workflow-builder**(对称 team-builder) |
| 系统 mcp | **oc-workflows**(tags:system) | **workflow-ops**(tags:system) |
| 工具 | 每个 *可路由* workflow → 一个 typed 工具(见下)+ `run_workflow`(dispatch 原语/逃生口)+ `list_workflows`(自省) | `wf_list`/`wf_show`/`wf_validate`/`wf_run(dry)`/`wf_catalog_json`(wrap `workflow.py` 子命令) |
| 类比 | — | **= team-ops 之于 team-builder**(wrap 现有引擎成 typed 工具) |

**★per-workflow 工具投影(路由面=description)★**:`oc-workflows` mcp **不再**只暴露一个通用 `run_workflow`,而是把**每个 workflow 投成一个独立 typed 工具**(工具名=workflow 名,description=该 workflow 的 `meta.description`+入参清单)。这样 LLM 在工具列表里**直接按描述一步选中**(符合 OC「路由面=description」律,见 [[routing-surface-is-description-owns-retired]]),不必先 `list_workflows` 再选。`run_workflow(name,inputs)` **降级为 dispatch 原语 / 逃生口**(给未投影的、泛调用、cron 不经此)。

**★选择性投影(用已有 `trigger.type`,非新概念)★**:只投 `trigger ∈ {event, manual}` 的流(被消息/手动触发、该上 LLM 路由面);`trigger == cron` 的定时流(weekly 等)**不投成 per-workflow 工具**(避免污染信息交互官工具面),但仍在 `list_workflows` 可见、`run_workflow` 可泛调、cron 自触发。**没引入新字段**——`trigger.type` 是 workflow yaml 本就有的。

**作用域纪律**:per-workflow run 工具只随 `oc-workflows` 给 **info-interaction-officer**(roster 只此一处 bind);workflow-ops 管理工具只随 **workflow-builder**。两个 mcp 各自只 bind 一个 profile → 其它 profile 全不生效。**无 core 新概念**:全是已有的 role/mcp/bind/trigger;实现纯在 mcp server 端(`workflows/mcp/{server,ops_server}.py`,均 **stdio** 内部 MCP=profile 拉起、不进 agentgateway,同 team-ops),`team/core/` 只各加一行 role + 一条 mcp 登记。**放置规则**:MCP server 与其 wrap 的子系统同住(workflow MCP 在 `workflows/mcp/`,对称 team-ops 在 `team/team-ops/mcp/`);`external/mcp/` 留给通向外部/第三方服务的连接器。真相源代码:`workflows/mcp/server.py`(per-workflow 投影 + `_tool_specs` 选择性)· `ops_server.py`(workflow-ops)· `selftest_workflows.py`。

### 10.5 历史:旧 Hermes 拆卡为实例级能力(已被 ADR 0112 取代)

> 本节以下不得用于 current 实现。当前动态/模板图都应编译为 Backlog Card DAG,
> 经 Brain Execution 域写入 Storage `work.unit`;Hermes 只可作为执行该卡的 Provider Hand。

**这是本轮最重要的认知纠偏。** 原生 Hermes `kanban_decompose.py`(`vendor/hermes-agent/hermes_cli/`)docstring 定论:
- 拆卡由 **`hermes kanban decompose` 或 gateway dispatcher 的 auto-decompose 循环**触发;读 **profile roster(名+描述)**,让**辅助模型 `auxiliary.kanban_decomposer`** 返回任务图 → 原子建子卡、连 root、root `triage→todo`。
- 拆卡是**系统行为**(dispatcher + aux 模型 + DB 原子写),**不是某个 profile 调工具**;路由靠 roster 的 `description`(选错回落 `default_assignee`)。
- "orchestrator profile" = root/triage 任务的 **assignee**(子卡全完后醒来判完成/加卡),任何 profile 可当,无需特殊配置。

→ **拆卡的真开关 = 实例 `config.yaml`**:`auto_decompose: true` + `auxiliary.kanban_decomposer`(模型)+ `dispatch_in_gateway: true`(OC 已全配)。**profile 侧零配置**:只需有好 `description`(被路由)。

**推论**:
- `toolset`(含 kanban)删除**不影响拆卡** —— 拆卡从不在 profile 的 toolsets 里。worker 领卡时 `HERMES_KANBAN_TASK` 自动给 kanban 工具(用于 complete/heartbeat/在递归子拆里 create);顶层拆卡走座舱 `team_commit`(brain-mcp 单写者,persona 闸,ADR 0009)。两路都不读 profile toolsets。
- `kanban-orchestrator` skill + `is_orchestrator` = **纯 OC 层 sugar**(OC 的 `/work plan` 路由 + `team_surface` 显示 + SOUL know-how),**原生拆卡不需要它**。保留与否是 OC 路由面的事,与拆卡能力无关。

### 10.6 schema 设计(扁平 union,非 per-kind 子 schema)

`team/core/catalog.schema.json` 每条 = 扁平对象:`name` + `labels{kind, hand, project, division?, tier?, tags?, substrate?}` + **top-level 标准协议字段**(`transport`/`endpoint`/`identity` for mcp · `license` for cc-plugin)+ `metadata`(松散)。设计规则(schema 自述):**top-level 只放行业标准协议字段;OC 分类全进 labels;松散进 metadata**。是 **K8s 式 envelope + kind 判别**,**非** per-kind `if/then` 条件 schema —— kind↔字段匹配靠约定/description,不被 schema 强制(`additionalProperties:false` 只挡未知字段)。标准字段集小(4 个)时够用;膨胀了再升 per-kind 子 schema。

---

## 11. tier/usage 双字段 + 外部学习源溯源 + 入册前评估门(2026-06-30 · ADR 0051/0052)

> 资源治理的两个**新增轴**:① 资源**该多基础/实际多常用**(0051);② 资源**从哪学来、入册前怎么评**(0052)。判据贯穿:**声明的进 `team/core`,实测的进 state 库;顶层只放协议标准信封,自定义沉 metadata/labels。**

### 11.1 双字段:声明 `tier`(Priority)vs 实测 `usage`(popcon)
治理的两个量是**不同种类**,必须分开存(否则『声明↔现实漂移』):

| | `tier` | `usage` |
|---|---|---|
| 性质 / 业界对应 | 声明、稳定 / Debian `Priority` | 实测、时变 / Debian popcon |
| 家 | `team/core`(`labels.tier`,git,可 select) | state 库(`$HERMES_HOME/projects/one-creator/`,经 `oc_paths.py`) |
| 谁写 / 谁读 | 人 / selector·gen·推荐器 | 机器(dispatch+CC hook,metadata-only)/ checkup·推荐器 |

铁律:usage 绝不进 `team/core/catalog.yaml`;tier 绝不进 state 库。只在**推荐器读时**撮合 `sort_key=f(tier 先验, usage 证据)`,不回写。反例钉死:`a-win` = tier-0 基础件**但** usage 极低,合并就表达不了。

### 11.2 `tier:0` = 共享货架(取代 execution-plan E6 base profile)
`tier:0` 资源装在**手全局作用域**(`~/.claude/` 等),供手**裸用(无 profile)**时有默认 skill/mcp/plugin;per-role profile 在货架默认上叠自己的 `bind`。对 E5『citizen 不得 profile-less』**豁免**(它是手全局默认,非某角色公民)。用 `hand`/`project` 既有轴定向。**比 E6 干净**:属性长在资源自身(单源),不造合成 base profile、不散进 `hands.yaml`。

### 11.3 `provenance`(SLSA 出处)+ 学习源注册表
从外部开源项目学来的资源/角色,带 `metadata.provenance`{`derived_from`→`team/reference/sources.yaml` id 外键, `ref`, `via`}。叫 `provenance` 不叫 `source`(业界 `source`=本制品自己仓库,与『从 X 派生』相反;SLSA `provenance` 才对)。每个学习源(yao-meta-skill/databuff…)= `team/reference/sources.yaml` 一条 + `team/reference/<id>/` 镜像 + `learn-from-<id>` miner skill + `sync-<id>.sh` 定期刷(= `reference/hermes-docs` 套路泛化 = 0046『源 C』)。`validate_roster` 4e 校验 `derived_from` ∈ 注册表(声明↔现实一致)。

### 11.4 入册前 subagent 评估门(扩 0046)
在 0046 的 HITL promote **之前**插一道 subagent:借 yao-meta-skill 8 维 rubric(裁剪)给 candidate 打分 → `keep/block/promotable` → **喂**创始人 HITL 门、**绝不自动 promote**(守 0046 红线:盲自动 promote 灌路由面降准 80→75)。借 yao 的**概念**(rubric/词汇),不 vendor 其运行时。

---

## 关联
- [`team-meta-model.md`](team-meta-model.md)(抽象骨架:节点/硬轴/selector/A2A)· [`team-paradigm.md`](team-paradigm.md)(标准件/个性化 · labels/axes/kind)· [`capability-materialization.md`](capability-materialization.md)(kind×hand 物化)· [`l2-platforms.md`](l2-platforms.md)(平台两轴/约束)· [`info-interaction-gateway.md`](info-interaction-gateway.md)(agentgateway)。
- 落地见 [`resource-model-execution-plan.md`](resource-model-execution-plan.md)(资源模型 E1-E6 + tier/usage/provenance E7-E11)· [`resource-kind-convergence-execution-plan.md`](resource-kind-convergence-execution-plan.md)(§10 kind 收敛:删 toolset + tags:system 落地)。ADR 0047 / 0048 / 0051 / 0052。
