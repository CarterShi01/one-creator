---
doc: design
title: "Domain Resource Protocol — 一级资源管理协议"
status: current
summary: "一级业务资源由 Domain Manifest 定义 truth / ops / facade / manager / disclosure;Storage Catalog 只统一其物理托管地址,不取代 truth owner;Progressive Disclosure 消费派生目录。"
canon: domain-resource-protocol
adrs: ["0113", "0112", "0110", "0104", "0101", "0034", "0036", "0055", "0069", "0076", "0080", "0081", "0091", "0095", "0097", "0099"]
last_reconciled: "2026-08-11"
---

# Domain Resource Protocol

本章回答一个边界问题：OC 的一级公民资源很多，Team 里又定义了管理这些资源的
profile，Brain MCP 里有统一 API，各资源目录下还有自己的 `*-ops/`。这些东西最终该怎么统一？

结论：

> **一级资源的统一点不是 Team，也不是 Brain MCP，而是每个 domain 自己的 Domain Manifest。**
> Team 只回答“谁能管”；Brain MCP 只回答“怎么统一暴露”；domain 自己回答“事实在哪里、
> 能怎么改、改完怎么验”。

Storage 是这套协议下方的**托管与寻址面**:Catalog 回答“这个 truth 的字节住哪、
用什么介质、怎样备份”,Domain Manifest 仍回答“这些字节意味什么”。两者不合并。

Progressive Disclosure 是本协议的下游投影层。它不应自己维护“有哪些资源 / URI / 写动作 /
manager / command”的事实；这些必须从 Domain Manifest 生成或校验。

---

## 0.5 落地实况(2026-08-08)

协议已从设计变成入库的编译链,**8 份 manifest 全部存在**:

```
<domain>/domain.yaml  ×8         声明源(schema: domain/core/domain-manifest.schema.json)
        + team/core/catalog.yaml (122 条能力)
        + team/core/commands/*.md      (4 份 command 文档)
   │ domain/ops/gen-domain-capabilities.py
   ▼
.gen/domain-capabilities.v1.json       能力名录 · 带 source_sha256 · 5 张索引
   ▼
kernel/disclosure_catalog.py           运行期读法:domain_summaries(L0) · command_bundle(L1)
```

| domain | manager | 状态 | resources | mutations | ops | commands |
|---|---|---|---|---|---|---|
| `context` | `context-manager` | implemented | 3 | 0 | 2 | 0 |
| `execution` | — | **none** | 3 | 0 | 1 | 0 |
| `goal` | `goal-manager` | implemented | 3 | 2 | 2 | 1 |
| `infra` | `infra-manager` | implemented | 3 | 0 | 4 | 0 |
| `memory` | — | **planned** | 3 | 5 | 1 | 0 |
| `project` | `project-manager` | implemented | 3 | 1 | 3 | 1 |
| `team` | `team-builder` | implemented | 3 | 1 | 3 | 1 |
| `workitem` | `workitem-manager` | implemented | 3 | 6 | 1 | 1 |

**15 个 mutation · 4 个 command · 6 个 manager profile · 17 个 ref scheme**
(`agent` `area` `artifact` `board` `component` `context` `goal` `hand` `kanban` `machine`
`memory` `project` `repo` `runlog` `team` `work` `workitem`),全部由索引派生、不手写第二份。

manifest 必填 12 项:`schema_version` `domain` `title` `summary` `truth` `refs` `resources`
`mutations` `ops` `manager` `commands` `disclosure`;选填 3 项:`harvest_specials`
`carriers`(ADR 0100 加的)`context_slots`。**必填即使为空也要显式写**——
`execution` 的 `manager: none` 与"忘了写"必须能区分开,这正是缺口可被 doctor 看见的前提。

---

## 1. 当前摸排

### 1.1 已经同构的声明型一级资源

| domain | truth | ops | public read boundary | Brain MCP facade | manager/profile 现状 |
|---|---|---|---|---|---|
| `team` | `team/core/{roster,resources,hands,commands,roles,skills}` | `team/team-ops/` + `team/materialize/` | `team/materialize/api.py` | `team://*` + `team_*` + `team_upsert` | `team-builder` 已有，复杂治理；`team-consult`/`team-discuss` 为只读咨询/议事 |
| `project` | `project/core/*.yaml` | `project/project-ops/` + `project/materialize/` | `project/materialize/api.py` | `project://*` + `project_upsert` | `project-learner` 已有但只产组合建议，不是 project declaration manager |
| `goal` | `goal/core/{areas,goals,focus}.yaml` | `goal/goal-ops/` | `goal/api.py` | `area://*` + `goal://*` + `area_upsert` + `goal_upsert` | ✅ `goal-manager` 已补齐(`implemented`) |
| `infra` | `infra/core/{machines,hands,components}.yaml` | `infra/infra-ops/` | `infra/api.py` | snapshot/adapters 已读；写主要经管理 profile | `infra-manager` 已有，显式 manage 允许改 as-code |
| `context` | 各域 `domain.yaml` 的 `carriers[]`(旧 `context-registry.yaml` 已随 M6 删除) | `context/ops/` | `context/api.py` | `context://index` + `repo://`/`work://`/`memory://`/`artifact://` templates | ✅ `context-manager` 已补齐(`implemented`);但 Context 仍是横切协议,不是普通业务 domain |
| `workitem` | Storage `work.runtime-db` + `workitem/core/*.schema.json` | `workitem/workitem-ops/` | `workitem/api.py` | `workitem_*` tools + `workitem://` resources | ✅ `workitem-manager` 已补齐(`implemented`),仍与 `/do`、`/next`、`oc-cockpit` 协作;6 个 mutation 是全域最多 |

### 1.2 仍主要住在 Brain MCP domain 内的资源

| resource family | current authority | current facade | 终态归属 |
|---|---|---|---|
| `memory` | 中心 Memory 空间 + global/project markdown | `memory://*` resources + `memory_*` tools + `learn_deposit` | Memory domain；需要自己的 manifest，但不要搬正文进 registry |
| `notebook` | `/notebook` 文件库 | `notebook://{path}` resource + notebook tools | Notebook domain；可作为 Project=`notebook-manager` 的项目级资源，也可升一级 |
| `task/card/run` | Storage `work.unit` 中的 Backlog Card/DAG + `work.runtime-db` 中的 lease/run event | `board://{project}/mine` + execution tools | Execution domain;Brain 保有业务语义,写 Card 复用 Backlog CLI |
| `record` | append-only metadata index | records tools / snapshot | Record domain；正文仍在原 authority，只存 metadata refs |
| `usage` | usage sweep 结果 | snapshot/adapters | Usage domain；派生观测，不是业务事实 |
| `identity/session` | users/session stores | users/session tools | Identity domain；属于控制面，不是 Team 角色事实 |

### 1.3 现有刺

这些刺不应在协议层面被合理化，而应作为迁移目标拔掉：

1. ~~名义上属于 Team 的 `resources.yaml`，事实上已登记全系统 `skill/mcp/cc-plugin/command/hook`。~~
   ✅ **已拔**(commit `ae5d6295`):升级为全局 Capability Catalog `team/core/catalog.yaml`
   (122 条)，Team 只保留 role/profile/binding 事实。
2. `team/core/commands/*.md` 与 `commands/README.md` 手写每个 command 需要的 resources/tools。
   终态应由 Domain Manifest 的 `disclosure.phases` 和 `commands` 反向生成或校验。
3. `brain-mcp/server.py` 手写注册 `context_resources_api` 的 extra modules。
   终态应由 manifest 编译出 Resource Provider Registry。
4. `profile_ask.py` 用常量白名单区分 consult/management profiles，且 management 只放了
   `infra-manager`。
   终态应由 manifest 的 `manager` + `capabilities` + `approval` 派生 profile/task 白名单。
5. ~~`project-learner` 是 portfolio diagnostician，不是 Project 声明 manager；`goal` 没有 manager。~~
   ✅ **已拔**:`project-manager` / `goal-manager` / `workitem-manager` / `context-manager` 均已补齐
   (6 个 manager profile 由 `managers_by_profile` 索引派生)，`project-learner` 保持只读建议角色。
   ⬜ 余 `memory`(`planned`)与 `execution`(`none`)两格未补 —— 这是今天真实的 manager 缺口。
6. `context` 容易被误当“第六个管理域”。它实际管理 ref/carrier/生命周期协议，不拥有底层正文
   —— 补上 `context-manager` 之后这条**更要守住**:有 manager 不等于它拥有正文。

---

## 2. 三条不可妥协的不变量

### 2.1 每个资源只有一个 Truth Owner

每个一级资源必须声明唯一 `truth.owner`。其他一切都只能是：

| 类型 | 可否写事实 | 说明 |
|---|---|---|
| `truth` | 可以 | 唯一权威，可能是 YAML、SQLite、文件树、外部系统 |
| `projection` | 不可以 | 可再生视图、snapshot、semantic card、README 自动块 |
| `cache` | 不可以 | 手侧可丢弃副本、物化产物、bundle |
| `facade` | 只经 truth owner | Brain MCP / CLI / HTTP 门面，本身不拥有业务事实 |

违反形式：

- 在 `resources://` 输出里存可写业务事实。
- 在 Cockpit snapshot 里回写或反推未知值。
- 在 Team registry 里复制 Project/Goal/Infra 的声明字段。
- 在手侧 materialization 中把 generated 文件当 truth 改。

### 2.2 操作统一为 Mutation Contract，不统一为 CRUD

Team 不是 CRUD；WorkItem 是状态机；Memory 是 append/search/promote；Context 多数是 ref/index。
强行叫 CRUD 会污染协议。

统一词汇应是：

```text
read        稳定地址读事实或投影
propose     起草变更，不写 truth
mutate      经 typed intent 改 truth
validate    确定性校验 truth
materialize 编译/分发可丢弃产物
observe     读取运行态或健康态
doctor      诊断漂移/恢复路径
audit       记录谁改了什么
```

每个 domain 只声明自己支持的动作子集。

### 2.3 管理权绑定 capability，不绑定 Hermes

Hermes、Claude Code、Codex 都是 L2 Engine。资源管理权不应语义绑定某个 Engine。

```text
能否管理 = principal × role × domain capability × approval policy
不等于 hand == hermes
```

Hermes 可以是默认脑侧承载；CC/Codex 也可以管理任意一级资源，只要它们拿到该 domain 的
management capability，并且写入必须经 manifest 声明的 mutation/ops 门。

### 2.4 Domain Mutation Approval 与运行时 Approval 分开

`approval: explicit-human-confirmation` 只描述 **domain mutation 草案确认**:
人已经看过将写入的 Project/Goal/WorkItem/Team draft 等变更，并明确点头。
这类确认必须先经 `approval_prepare` 落一条 metadata-only receipt，再把返回的
`approval_ref` / `approval_choice` / `approval_source` 透传给 mutation facade。

稳定形态:

```text
records://approval:<surface>:<name>:<confirmation_id>
```

| source | 谁用 | 说明 |
|---|---|---|
| `command:/<name>` | 本地手的 `/project`、`/ocgoal`、`/do`、`/work`、`/next`、`/team` | command 在用户确认后准备 approval；声明草案可传 `confirmation_prefix + draft_payload` 由工具端算 hash |
| `cockpit:<name>` | 公网 panel / cockpit 写入口 | panel 在调用 domain mutation 前准备 approval；不要在 panel 侧手拼 approval ref |

`approval_prepare` 不是通用 Records 写面:它只写 `type=answer/outcome=answered` 的窄确认回执,
草案正文不入账。命令或座舱重试同一次确认时,复用同一 `confirmation_id`;草案改过就重新准备。

不要把它和运行时待人项混成一类:

| 类型 | truth source | approval_ref |
|---|---|---|
| domain mutation 草案确认 | Records approval receipt | `records://approval:...` |
| `agent_run_approve` | Gateway run approval | `<run_id>/<approval_id>` |
| `work_respond` 热恢复 | Kanban pending item + Gateway resume handle | `<run_id>/<request_id>` |

后两者的事实源是运行时 pending/approval 本身,不是 domain mutation 草案;强行改成 Records
approval receipt 反而会复制运行时状态。

---

## 3. Domain Manifest

每个一级资源目录应放一份 `domain.yaml`，作为该 domain 的 manifest。它是协议事实源，不复制
业务数据本身。

```yaml
schema_version: 1
domain: project
title: Project
summary: 项目归属、Area/Goal 连接和交付容器

truth:
  kind: declaration-yaml
  owner: project
  paths:
    - project/core/*.yaml
  public_read_boundary: project/materialize/api.py

refs:
  schemes:
    - project

resources:
  providers:
    - brain-mcp/domains/project/project_resources.py
  read:
    - uriTemplate: project://index
      visibility: scoped
    - uriTemplate: project://{project}
      visibility: scoped

mutations:
  - name: project_upsert
    kind: upsert
    writes:
      - project/core
    forbidden_fields: [exposure]
    approval: explicit-human-confirmation
    implemented_by: brain-mcp/usecases/declare.py

ops:
  validate:
    - python3 project/materialize/model/validate_projects.py
  checkup:
    - python3 project/project-ops/checkup.py
  materialize:
    - python3 project/materialize/compile/apply.py

manager:
  profile: project-manager
  hand: "*"
  skills:
    - project-governance
  tasks:
    - review
    - propose
    - mutate

commands:
  - name: project
    purpose: explicit-domain-entry
    phases: [inspect, propose, mutate, validate, materialize]

disclosure:
  l0:
    route: domain-summary
  l1:
    command_bundle: project
  l2:
    resources: [project://index, project://{project}]
  l3:
    tools: [project_upsert]
```

字段含义：

| 字段 | 谁消费 | 说明 |
|---|---|---|
| `truth` | validators / docs / ops | 唯一事实源和公共读门 |
| `refs` | context parser / WorkItem validator | 稳定引用 scheme，避免各处自持正则 |
| `resources` | MCP resources/list/templates | 有稳定地址的读面 |
| `mutations` | Brain MCP / CLI / approval gate | 写动作契约，不限 CRUD |
| `ops` | CI / manager / doctor | 确定性机械工具 |
| `manager` | Team compiler | 反向校验 roster 中存在 profile，并给它绑定 skill/capability |
| `commands` | command compiler | 生成或校验 `/project` 等显式域入口 |
| `disclosure` | disclosure compiler | 生成 L0-L3 暴露层 |

---

## 4. 各资源的终态形状

### 4.1 Team

Team 是最复杂的一类，但不破坏协议。

```yaml
domain: team
truth:
  kind: declaration-yaml
  owner: team
  paths:
    - team/core/roster.yaml
    - team/core/hands.yaml
    - team/core/roles/*.md
    - team/core/skills/*.md
  public_read_boundary: team/materialize/api.py
mutations:
  - team_upsert
  - team_draft_create
  - team_draft_decide
  - team_apply
ops:
  validate: [python3 team/materialize/model/validate_roster.py]
  checkup: [python3 team/team-ops/checkup.py]
  materialize: [bash team/materialize/compile/dispatch.sh]
manager:
  profile: team-builder
  skills: [team-ops-lifecycle]
```

要拔的刺：`resources.yaml` 里除 Team 自身资源外的全局 capability 登记，应迁到全局
`capability-catalog.yaml` 或由各 domain manifest 汇总生成。Team 只保留 role/profile/binding。

### 4.2 Project

Project 当前已有 declaration、resource、upsert、checkup，但 manager 混在 `project-learner`。

终态：

- `project-manager`：管理项目声明，允许 propose/mutate/validate/materialize。
- `project-learner`：组合层诊断，只读，只产建议，不改声明。

这两个必须拆开。否则“被考核者能改指标/输入”的 Goodhart 风险会进入 Project。

### 4.3 Goal / Area / Focus

Goal/Area 已有 truth、ops、resources、mutations。缺 manager。

终态：

- `goal-manager` 管 `goal/core/{areas,goals,focus}.yaml`。
- `goal_upsert` 仍不得写 `status`。
- `area_upsert` 仍不得写 `budget/status`。
- `focus` 是 founder-only 的当前注意力声明，写入应比普通 goal/area 更严格，可单独建
  `focus_update` mutation，而不是混进 `goal_upsert`。

### 4.4 Infra

Infra 已最接近终态：truth 在 `infra/core`，ops 在 `infra/infra-ops`，manager 是
`infra-manager`。

**那根刺已经拔了**(`e5cc733c`)：management profile 闭集现由
`disclosure_catalog.profile_ask_management_profiles()` 从各域 manifest 的
`manager.profile_ask` 派生，不再是 `MANAGEMENT_PROFILES = {"infra-manager"}` 硬编码特判。
`brain-mcp/domains/team/profile_ask.py` 里仅剩一处**同值兜底**(catalog 读不出时)，
它是授权闸上的 fail-open，属独立议题，见 ADR 0104「明确不做」。

**写模型:本域刻意无 typed mutation(ADR 0104)。** `mutations` 恒为空、`manager.tasks`
**不含** `mutate` —— infra 的写是 `infra-manager` profile 直编 as-code YAML，
审计边界是 git commit(带 author 与 diff)而非 `mutation_contract`。
三条支撑判据(写的语义单元跨多文件 · 声明正文 14% 是条目内人读散文 ·
基座 `upsert_entry` 的零缩进前提与 infra 三张表的 2 缩进不兼容)与重开条件见
[ADR-0104](../adr/0104-infra-write-model-profile-direct-edit-without-contract.md)。

> **无契约 ≠ 无校验**:`ops.validate` / `checkup` 与 `infra/api.py` 的 fail-loud 读门
> (缺 `jsonschema` 抛 `SchemaValidatorMissing`,不静默降级)一道不少。

### 4.5 WorkItem

WorkItem 不能按 YAML CRUD 设计。它是业务改变状态机。

```yaml
domain: workitem
truth:
  kind: sqlite-store
  owner: workitem
  paths:
    - storage://work.runtime-db:workitem
  public_read_boundary: workitem/api.py
mutations:
  - workitem_create
  - workitem_accept
  - workitem_abandon
  - workitem_update
resources:
  read:
    - workitem://index
    - workitem://{workitem}
ops:
  validate: [python3 workitem/workitem-ops/validate_workitems.py]
manager:
  profile: work-manager
  tasks: [intake, inspect, accept, abandon]
```

`/do` 和 `/next` 可以继续是主要入口；`/work` 是显式 domain entry。是否需要单独
`work-manager` 可以后置，但 manifest 里必须能表达 WorkItem 的 mutation contract。

### 4.6 Context

Context 是横切协议，**但今天它确实持有 Memory 正文的写面** —— 这一节曾经写反,
2026-08-10 按现状重写。

> ⚠️ **本节此前是全仓最久的一处「设计文档与代码互相矛盾」。**
> 旧文写着 `does_not_own: [memory bodies]`,而 `context/domain.yaml` 的 `mutations[]`
> 有 5 条全在写 `$OC_MEMORY_ROOT`。核提交顺序才定的性:**陈的是本节,不是 manifest。**
> ADR 0101(`f1543fed`)删 `memory/` 顶层时**有意**把正文写面交给 context,
> 同一个提交改了本文档却没碰这一节。
> 教训与 ADR 0104 是同一条:**空着的 `owns`/`does_not_own` 不是「还没写」,是一处沉默的矛盾。**

现状(以 `context/domain.yaml` 为准,那里已如实填上):

```yaml
domain: context
truth:
  kind: declaration-yaml
  owner: context
  paths:
    - context/domain.yaml
    - context/core/*.schema.json
    - storage://memory.global              # ← OC 全局 Memory 正文
    - storage://project.memory/{project}   # ← 项目 Memory 正文
  owns:
    - ref-syntax
    - carrier-lifecycle
    - harvest-destinations
    - context-budget-slots
    - memory-body-write-surface            # ⚠️ 现状,非终态 —— 见下
  does_not_own:
    - repo document bodies
    - artifact bodies
    - user profile                         # ADR 0021 红线:federated
    - hand session transcripts
```

`context-manager` 管的是 registry / ref 语法 / carrier lifecycle;
它**另外**还挂着 5 条写 Memory 正文的 mutation,而那 5 条的 `implemented_by`
全在 `brain-mcp/domains/memory/`(运行期域)—— context 只是它们的**声明落点**。

> **未决**:`memory-body-write-surface` 该不该留在这里,取决于一个更前置的问题 ——
> **context 到底该不该是一级公民?** 它的 `core/` 里声明数据为 **0**(七个公民里唯一
> 填不满 ADR 0103 五段骨架第一段的),形态更像 `domain/` 那样的**非公民元规范模块**。
> 该问题单独裁决,不由迁移顺手带过。裁成非公民,这一条随之移走。

### 4.7 Memory

Memory 的 truth 是正文空间，不是 semantic catalog，也不是 context registry。

终态：

- `memory-manager` 管 memory 写入规则、promote/harvest、global/project memory 健康。
- `learn_deposit` 是 mutate/promote 入口。
- `memory://*` 是 read resources。
- 手侧 cache 明确标 `cache.generated_from`，不得回写成第二 truth。

### 4.8 Notebook

Notebook 当前有项目级 manager 形态：`notebook-gardener`、`notebook-synthesizer`、`notebook-editor`。

终态可二选一：

1. 保持它是 `Project=notebook-manager` 下的 project-scoped resource family。
2. 升为顶层 `notebook` domain。

如果升一级，则：

- `notebook-gardener`：observe/checkup/propose，只新增报告。
- `notebook-synthesizer`：promote/summarize，只新增周复盘。
- `notebook-editor`：human-driven mutate，需要强确认。

三者不能合成一个万能 manager。

### 4.9 Execution / Task / Card / Run

ADR 0112 后,Hermes Kanban 已退役。Execution 业务域拥有 Card/DAG/Run 语义,物理上分两种介质:

- Card/DAG 在 Storage `work.unit` 中的 Backlog Markdown;
- lease/run event 在 principal-scoped Storage `work.runtime-db`;
- 写 Card 经 Backlog CLI,读按稳定字段直解 Markdown;
- `board://{project}/mine` 是 hand-safe read resource,`kanban_*` 名称仅作兼容门面;
- WorkItem 仍只引用 root Card,不复制 Card/DAG/Run 事实。

### 4.10 Record / Artifact / Usage / Identity

- `record`：append-only metadata index，正文只放 refs。
- `artifact`：WorkItem accepted 后的 artifact index；正文留 repo/memory 等原 authority。
- `usage`：观测派生，不是业务 truth。
- `identity`：principal/user/session/hands 控制面 truth，不属于 Team role。

这些都可纳入 Domain Manifest，但 `truth.kind` 不同，mutation 子集也不同。

---

## 5. Progressive Disclosure 的位置

Disclosure Plane 是 Domain Manifest 的编译结果。

```text
Domain Manifest
  ↓
Capability Catalog
  ↓
Disclosure Compiler
  ↓
L0 domain route
L1 command bundle
L2 resource templates/list
L3 tool schema / CLI help / profile body / skill body
```

各层数据来源：

| disclosure layer | 数据源 | 不再手写在哪里 |
|---|---|---|
| L0 域路标 | `domain.summary` | 不在 CLAUDE/command README 里手排 |
| L1 command bundle | `commands[]` + `disclosure.l1` | 不在 `commands/*.md` 中手列工具全集 |
| L2 resource URI | `resources.read[]` | 不在 `server.py` 手拼 extra modules |
| L3 write tools | `mutations[]` | 不在 `persona.py` 手维护裸字符串语义 |
| manager profile | `manager.profile` | 不在 `profile_ask.py` 常量白名单 |
| skills | `manager.skills` | 不靠 roster 手工隐式约定 |

保留 command markdown，但它应成为人类交互文案，不再是能力事实源。它引用：

```text
由 domain manifest 生成的能力档
```

---

## 6. 全局 Capability Catalog

`team/core/catalog.yaml` 的真实角色已超出 Team。终态要把它拆成两层：

```text
domain manifests         各 domain 声明自己的 resources/mutations/commands/manager
        ↓
capability-catalog.yaml  编译产物：全系统 capability index
        ↓
team compiler            只把 capability 绑定给 profile/hand
disclosure compiler      只决定何时列给 agent
platform materializer    CC/Codex/Hermes 各自投影
```

Capability Catalog 是派生物或半派生物，绝不能成为业务事实源。它只登记能力，不登记
Project/Goal/WorkItem 的业务内容。

---

## 7. CC / Codex / Hermes 平级管理

平级不是“每个手都能绕过 repo 改 YAML”，而是：

```text
同一个 domain management capability
可投影给 Hermes / Claude Code / Codex
写入都走同一 mutation contract
写后都跑同一 ops.validate/checkup
```

平台差异只在 materialization：

| Engine | 投影 |
|---|---|
| Hermes | 原生 profile + MCP/stdin ops |
| Claude Code | slash command + subagent/profile + MCP resources/tools |
| Codex | `oc-commands/` 降级指令 + AGENTS.md + MCP/CLI |

权限不靠 Engine 名称，靠：

```text
principal + role + domain capability + approval policy
```

例如 `project-manager` 可在 CC 上运行，但 `project_upsert` 仍要求 explicit confirmation，
`exposure` 仍不可写。

---

## 8. 迁移路径

### P1: 先立 manifest，不改行为

为 `team/project/goal/infra/context/workitem` 增加 `domain.yaml`，只描述现状。

机器闸：

- manifest 指向的 truth path 必须存在。
- manifest 指向的 ops 必须可执行或标 `planned`。
- manifest 指向的 manager profile 必须在 roster 中存在。
- manifest 的 resource templates 必须出现在 `context://index`。

### P2: 反向校验现有手写清单

- `team/core/catalog.yaml` 中的 command/hook/mcp/skill 必须能追溯到某个 manifest 或明确标
  `platform/global`。
- `/team` `/work` `/project` `/ocgoal` 的 tool/resource 引用必须能追溯到 manifest。
- `server.py` 注册的 resource API 必须能追溯到 manifest。

### P3: 编译生成 disclosure catalog

新增 `domain/materialize/compile/disclosure.py` 或全局 `oc/catalog/compile.py`：

- 生成 L0 domain summaries。
- 生成 L1 command bundles。
- 生成 MCP resource provider registry。
- 生成 profile_ask manager whitelist。
- 生成 command README 表格。

### P4: 拔掉 Team 母域错觉

- 将全局能力登记从 `team/core/catalog.yaml` 迁到 `team/core/catalog.yaml`
  或改名为 `oc/core/capabilities.yaml`。
- Team 只保留 roster/profile/binding，消费 catalog。
- `team-builder` 继续管理 Team domain；不再拥有其他 domain 的资源定义。

### P5: 补齐缺失 managers

- `project-manager`
- `goal-manager`
- `context-manager`
- `memory-manager`
- 必要时 `work-manager`

这些 profile 可投影给 Hermes/CC/Codex，不默认 Hermes-only。

---

## 9. 新的不变量

1. 每个一级 resource family 必须有且只有一个 `domain.yaml`。
2. 每个 manifest 必须声明唯一 `truth.owner`。
3. `projection/cache/facade` 不得被声明为 truth。
4. 每个 mutation 必须声明 `writes`、`approval`、`implemented_by`、`validate_after`。
5. 每个 resource URI template 必须能追溯到一个 manifest。
6. 每个 command 的 domain 能力引用必须能追溯到 manifest。
7. 每个 manager profile 必须由 manifest 声明，roster 只实现它。
8. Team registry 不得复制其他 domain 的业务 truth。
9. Brain MCP app 不得持业务 truth；只装配 app facade。
10. Context registry 只拥有 ref/carrier/lifecycle，不拥有底层正文。

---

## 10. 终态一句话

```text
Domain Manifest 是一级资源的宪章；
Domain core 是唯一事实；
Domain ops 是确定性机械治理；
Brain MCP 是统一 facade；
Team profile 是治理操作者；
Skill 是治理手艺；
Progressive Disclosure 是 manifest 的上下文投影。
```

这样才能同时成立三件事：

1. Hermes / Claude Code / Codex 可平级管理一级资源。
2. 每种资源全局只有一个 truth source。
3. 能力披露常驻成本随 domain 数增长，而不是随工具/角色/资源数量增长。
