---
doc: design
title: "team/core — 标准声明协议与物化设计(资源协议 + label 体系〔重点 hand〕+ 物化两性质 + 管线)"
adrs: ["0034", "0036", "0045", "0047", "0048", "0051", "0007"]
last_reconciled: "2026-07-01"
---

# team/core — 标准声明协议与物化设计

> **本文 = `team/core/` 的单一权威入口**:① core 层的**标准声明协议**(一切资源/角色怎么写);② **label 体系**(scope/分类的唯一机制),其中**重点讲 `hand`**;③ `hand` 作为物化目标引出的**物化两性质**(内容搬运 vs 指针握手);④ core → 手的**物化管线**。
>
> 与邻居文档分工(不重复,只交叉引用):
> - 目录级结构 + 迁移波次 → [`team-layout.md`](team-layout.md)
> - 节点/硬轴/selector 完整语法 + A2A → [`team-meta-model.md`](team-meta-model.md)
> - 底座/资源/profile 同心圈 + 两模式 → [`resource-model.md`](resource-model.md)
> - command/hook 升一等 kind + capability-matrix → [`flat-artifact-kinds.md`](flat-artifact-kinds.md)
>
> 本文是它们在**「core 声明协议 + 物化」**这个切面上的收口,`hand` 与物化两性质是主轴。

---

## 0. 一页结论

- **core = 你唯一手写的真相源(声明层)**。它只回答两个问题:**「有哪些元素」**(角色 / skill / mcp / cc-plugin / command / hook)+ **「给谁」**(labels 声明 scope)。它**不回答**「怎么物理落到某只手」——那是 materialize(确定性编译器)的事。
- **统一声明协议**:一切资源都是 `name + labels(必含 kind)+ 可选 payload + metadata`;**labels 是 scope/分类的唯一机制**,**selector 是唯一查询语**(资源与角色同一套,对称)。
- **`hand` = 执行器硬轴,也是物化的目标**。core 里的声明最终要"渲染进某只手的原生位";**落法按 kind 分两种性质**:**内容搬运**(skill/command,OC 持本体 copy 过去)vs **指针握手**(cc-plugin/mcp,OC 零副本、只递指针给手的原生包管理器/连接器,从源下载生效),hook 居中。**这条结论决定了谁有 `core/` 目录、谁没有。**
- **as-code 纪律**:声明↔现实一致即编译失败(`validate_roster`)。改 team 先改 core,再跑 `install-team.sh` 编译部署。

---

## 1. core/ 布局:元素定义 vs 协议件

判据(承 `team/core/README.md`):**core 只放「元素定义」(名词:有哪些能力/角色)**;派生(IR)、动作(hook 触发)、过程(怎么落手)、运行态(squad)一律出 core。

| 文件 / 目录 | 角色 | 是什么 |
|---|---|---|
| `resources.yaml`(+`resources.schema.json`) | 注册表(索引)| **能力清单**:所有 skill/mcp/cc-plugin/command/hook,定义一次被引用 |
| `skills/<name>.md` | 内容本体 | OC 自建 SKILL.md(`resources.yaml` 指向它;外部 skill 装时拉,不在此)|
| `commands/<name>.md` | 内容本体 | **控制面命令 prompt 本体**(flat-artifact-kinds:`kind:command` 的可移植体)|
| `roles/<role>.md` | 内容本体 | **角色灵魂**:每个角色的系统提示(`roster.yaml` 指向它)|
| `roster.yaml`(+`roster.schema.json`) | 注册表(索引)| **团队名册**:有哪些角色 + defaults/bindings(组级绑定)|
| `labels.yaml` | **协议件** | 闭集 label 的**合法值域单一真相源**(selector 值域;§3)|
| `roster.example.yaml` | fixture | selftest 样例花名册 |

**两处相对旧 README 的更新(本文为准)**:
- **`commands/` 是新本体目录**(flat-artifact-kinds:command 从 `render/commands/` 升为 `core/commands/` 的一等 kind)。
- **hook 声明进 `resources.yaml`(`kind:hook`)**,原 `render/hooks.yaml` **已退役**;hook 的 CC impl 脚本住 `render/cc/hooks/`(每手实现件,**非可移植本体,故不在 core**;见 §3.4.3)。

> **注册表 + 本体都在 core = core 是唯一真相源。** 但**不是所有 kind 都有本体**:mcp/cc-plugin 只在 `resources.yaml` 留指针(endpoint / marketplace 引用),无本体目录——原因见 §3.4.2。

---

## 2. 标准声明协议(`resources.yaml`)

每条资源 = 一个对象。**顶层信封原则(ADR 0047)**:顶层只放**协议标准字段**(Agent Skills / MCP 的标准),**OC 自定义分类全进 `labels`**,**松散元数据进 `metadata`**。

```yaml
- name: <唯一名>                      # 必填
  labels:                            # 必填,必含 kind
    kind: skill|mcp|cc-plugin|command|hook
    hand: '*'|hermes|claude-code|codex
    project: '*'|<slug>
    division: <组织树节点>            # 选填
    tier: 0|1|2|3                     # 选填
    tags: [...]                       # 选填(开集)
  description: "..."                  # 选填(路由/展示面)
  license: MIT                        # 选填,顶层信封:Agent Skills 跨-kind 共享标准(skill + cc-plugin 共用)
  # ── kind-exclusive payload 收进【<kind> 块】(opt-B:不平铺顶层,块名 = kind)──
  mcp:       {transport, endpoint, identity}
  cc-plugin: {url}                    # license 是共享标准 → 留顶层,不入块
  command:   {argument-hint}          # 逐字对齐 CC frontmatter(连字符)
  hook:      {intent, file, gate, matcher, scope, enabled}
  metadata: {provenance: {derived_from, ref, via}, note, nature}   # 选填
```

- **顶层信封 vs kind 块(ADR 0047 + opt-B 收敛)**:顶层只放**跨-kind 共享/协议标准**字段(`name/labels/description/license/metadata`);**某 kind 独占的 payload/机制**一律收进以 **kind 名**为键的嵌套块,**不平铺顶层信封**(避免单一 kind 把共享信封撑胖)。
- **schema = `resources.schema.json`**,顶层 + 每个 kind 块都 `additionalProperties:false` → **加字段必须先登记进对应块**(挡拼写漂移)。
- **运行期回升(非持久)**:`roster_resolver.load_resources(normalize=True)` 把 `<kind>` 块内字段回升到顶层 `r[field]`(同 `labels.kind → r['kind']` 老办法),故下游消费者(tools_view/emit/adapter…)读 `r['endpoint']`/`r['intent']` 不变;文件/schema 真相是嵌套形。
- **每 kind 的 payload 差异是声明的,不是特判**:

| kind | kind 块 payload | 共享顶层字段 | 有可移植本体? | core/ 家 |
|---|---|---|---|---|
| skill | —(无块) | license | ✅ SKILL.md | `core/skills/` |
| command | `command:{argument-hint}` | — | ✅ prompt.md | `core/commands/` |
| mcp | `mcp:{transport,endpoint,identity}` | — | ❌(endpoint) | 无 |
| cc-plugin | `cc-plugin:{url}`(通常空) | license | ❌(marketplace 引用) | 无 |
| hook | `hook:{intent,file,gate,matcher,scope,enabled}` | — | ❌(impl 每手) | 无(impl 住 `render/cc/hooks/`) |

---

## 3. label 体系(重点)

### 3.1 label = scope/分类的唯一机制

OC 不给资源/角色发明专用字段来表达"给谁/在哪用",**统一用 labels + selector**(K8s label selector 心智)。`labels.yaml` 是**闭集 label 值域的单一真相源**:`validate_roster` 校验每个闭集 label 的每个值 ∈ 登记表(含 `'*'`),typo/漂移即红。加新值 = 改 `labels.yaml`(刻意注册)。

### 3.2 六个维度

| 维度 | 闭集? | 语义 | 值域 |
|---|---|---|---|
| **kind** | ✅ | 资源类型判别 | `skill, mcp, cc-plugin, command, hook`(flat-artifact-kinds 后 5 个)|
| **hand** | ✅ | **执行器轴(硬轴)** | `*, hermes, claude-code, codex`(须对齐 `hands.yaml`)|
| **project** | ✅ | 项目轴 = 看板 slug | `*, one-creator, monge-ai, idea-factory, notebook-manager` |
| **division** | ✅ | 组织树(支持 `~` 子树匹配)| `leadership/engineering/product/.../meta/knowledge` |
| **tier** | ✅ | 本质层级(= Debian Priority)| `0/1/2/3`;**0 = 基础共享货架**(装手全局、豁免孤儿检查,ADR 0051)|
| **tags** | ❌(开集)| 自由分类 | 不登记 |

**selector**(唯一查询语)= `== / != / in / ~(子树)/ and / or / not / *`;资源侧与角色侧**同一套**(对称原语 `select_resources` ⟷ `roles_matching`)。完整语法见 [`team-meta-model.md`](team-meta-model.md) §3。

**硬轴 = `hand` / `project`(改它资源 resolve 就变)**,故有额外纪律:**每条 role/resource 的 labels 必须显式声明硬轴,不许靠 `defaults` 继承**(`validate_roster` 4b;继承硬轴 = 漂移向量)。硬轴集合极稳定(改它=重大架构变),故**由 `validate_roster` 常量 `HARD_AXES` 强制,不再作 roster `axes:` 字段**(flat-artifact-kinds 收敛:单读点的声明不值当作数据字段)。

### 3.3 kind 速览(五平级,详见 flat-artifact-kinds)

- **能力 kind**:skill(模型可达纪律)· mcp(工具服务)· cc-plugin(CC 插件包)· command(用户编排入口)。
- **plumbing kind**:hook(harness 事件自动化,确定性,非模型内容)。
- 纪律:别让「模型能干什么」(能力)和「harness 自动做什么」(plumbing)糊在一起,用 `metadata.nature: capability|plumbing` 备注。

### 3.4 hand(重点中的重点)

#### 3.4.1 hand 是什么

- **hand = 执行器轴(硬轴)**:一个资源/角色归哪只手执行。值 `{*, hermes, claude-code, codex}`,**必须对齐 `render/hands.yaml` 的 `hands` 键**。
- `hand: '*'` = 全手共享;具体值 = 限定某手。
- **hand-fused kind(结构不变式,ADR 0045)**:kind 名带手前缀(`cc-*` / `codex-*`)⇒ 该资源 `labels.hand` **必须 == 前缀对应的手,不许 `'*'`**(把 hand 编进 kind 名 = 结构性杜绝 `hand:'*'` 漂移;`validate_roster` 4c)。

#### 3.4.2 ★hand 是物化的目标 → 物化的两种性质(内容搬运 vs 指针握手)

core 里的每条声明,最终要**渲染进某只手的原生位**。但**"物化"对不同 kind 是两种本质不同的动作**——**这条结论决定了谁有 `core/` 目录、谁没有**:

| 性质 | kind | 物化 = 做什么 | OC 存副本? |
|---|---|---|---|
| **内容搬运** | skill / command | copy 本体进手原生位(`.claude/skills/`、`.claude/commands/`)| ✅ 有 `core/` |
| **指针握手** | cc-plugin / mcp | 只递指针给手原生包管理器,从源下载生效 | ❌ 零副本、无 `core/` |
| **居中** | hook | 声明是指针,CC impl 是每手本体 | 半 |

展开:

- **内容搬运(skill / command)**:OC **持有可移植本体**(`core/skills/<n>.md`、`core/commands/<n>.md`),物化 = 把本体 **copy** 进手的原生位。所以它们**有 `core/` 目录**。
- **指针握手(cc-plugin / mcp)**:OC **不搬内容**,只把声明指针递给**手的原生包管理器/连接器**,真正的下载与生效在手侧、从**源仓库 / endpoint**。所以它们**零副本、无 `core/` 目录**。
  - cc-plugin 两形态(均零副本、从源生效):① **配置模型**——写手 `settings.json`(`enabledPlugins` + `extraKnownMarketplaces`)→ CC 启动自装;② **CLI 模型**(install-team 实际走的,躲 settings 合并 bug)——`claude plugin marketplace add <repo>` + `claude plugin install <slug>@<market>`。
  - mcp 同理:握手 = 注册 endpoint(`claude mcp add` / `codex mcp add --url`),不搬 server 代码。
- **居中(hook)**:**声明**(intent/gate/scope)是**指针**、进 `resources.yaml`;但 **CC impl bash 是每手本体**、copy 进 `~/.claude/hooks/oc-<name>.sh`。故 impl 住 `render/cc/hooks/`(挨着 CC adapter,**非可移植 → 不进 core**);Codex 无 hook → 降级成 AGENTS.md standing 文字。

> **一句话锁死:core 里有没有某 kind 的目录,取决于它物化时是"内容搬运"还是"指针握手"。** skill/command 内容搬运 → 有 `core/` 本体;cc-plugin/mcp 指针握手 → 零副本无目录;hook 居中 → 声明进注册表、impl 留 adapter。这就是为什么 `core/` 只有 `commands/ roles/ skills/` 三个本体目录。

#### 3.4.3 hand 的能力矩阵(`render/hands.yaml` `projection`)

"某 kind 在某手怎么落 / 落不了怎么降级" = 每手声明的 **capability-matrix**(借 wshobson,落到 OC 既有 `projection` 描述符):

| projection 段 | 表达什么 |
|---|---|
| `content` = `{skills_dir, rules_file, mcp}` | 内容各格的原生位(= emit target)|
| `ambient` = `{supported, mechanism}` | hook 原生支持与否(= hook 的 native/degrade 开关)|
| `emit` = `{command, hook}` | flat-kind 逐类型投影策略:`native \| degrade \| skip` |

例:CC `{command:native, hook:native}` · Codex `{command:degrade, hook:degrade}` · Hermes `{command:skip, hook:skip}`(动词/自动化在 Hermes 原生)。详见 [`flat-artifact-kinds.md`](flat-artifact-kinds.md)。

#### 3.4.4 解析作用域随 kind 而异

- **skill / mcp / cc-plugin** → **per-role**(每 subagent 能力,走 `roster_resolver.resolve_resources` / `RESOURCE_KINDS`)。
- **command / hook** → **hand-global**(每手全局面/plumbing,走 `render/emit.py`,**不进 `RESOURCE_KINDS`**,避免泄进 subagent profile)。
- 这正是"打平 = 同一注册表 + 同一 IR + 同一 matrix,**不等于**同一解析作用域"——每 kind 在它天然的作用域解析。

### 3.5 project / division / tier 速览

- **project**:`'*'`(全局)或 slug;项目级角色/资源用它收窄(ADR 0034 投影,不联邦到项目 repo)。
- **division**:组织树,`~` 子树匹配(`division ~ engineering` = 该节点 + 所有子孙),组级 binding 靠它去重。
- **tier**:声明的本质层级(非实测流行度);`tier:0` = 基础共享货架(profile-less,装手全局,**豁免孤儿检查 E5**)——command/hook 与共享 MCP(a-browser 等)都在此列。

---

## 4. 物化管线(core → 手)

core(声明)经**确定性编译器 `materialize/`** 落到手,五段动作动词流水线(详见 [`team-layout.md`](team-layout.md) §4):

```
resolve(解析 roster/selector) → check(as-code 校验) → assemble(平台无关 Manifest IR)
   → render(projector 后端 + per-hand adapter) → install(推到运行实例)
```

- **两条 IR 线 + 一条 hand 线**:`manifest_for_profile`(per-role,带 identity)· `manifest_for_scope`(equip/项目)· `manifest_for_hand`(hand-global,填 command/hook;flat-artifact-kinds)。
- **两个投影后端**:`self`(Hermes=gen-profiles / CC 现行=cc-apply)· `ruler`(外部工具扇出 rules+skill+mcp,缺则 guard 降级)。
- **加一只手 = 写一个 adapter**(`render/<hand>/apply.sh`)+ `hands.yaml` 填一条 `projection`;core/解析/IR/校验全 hand-agnostic,不动。

---

## 5. as-code 一致性(声明↔现实漂移即编译失败)

`materialize/check/validate_roster.py` 把创始人反复踩的漂移类 bug 写成可跑不变式(CI 拦死):

schema · selector 键合法 · 资源存在(no dangling)· card↔string 同源 · **硬轴显式(4b)** · **hand-fused kind↔hand(4c)** · 无 profile-less 孤儿(4d,tier:0 豁免)· provenance FK(4e)· 学习源面(4f)· **flat-kind 本体/impl 存在(4g:command 有 `core/commands/<n>.md`;hook intent 合法 + `render/cc/hooks/<file>` 在)** · selector↔profile · handoff↔hand · routes 无环。

> 原则(承 [[consistency-invariants-as-ci-rules]]):**「两者必须一致」写成 validator 规则,漂移即红 = OC 的 as-code 真义。**

---

## 6. 关联 + 代码锚点

- **文档**:[`team-layout.md`](team-layout.md)(目录/波次)· [`team-meta-model.md`](team-meta-model.md)(selector/A2A)· [`resource-model.md`](resource-model.md)(底座/profile)· [`flat-artifact-kinds.md`](flat-artifact-kinds.md)(command/hook 打平 + capability-matrix + 物化两性质 §3.1.1)· [`team-paradigm.md`](team-paradigm.md)(标准件/个性化)。
- **代码锚点**:`team/core/README.md` · `team/core/labels.yaml` · `team/core/resources.yaml`(+`resources.schema.json`)· `team/core/roster.yaml`(+`roster.schema.json`)· `team/core/{skills,commands,roles}/` · `team/materialize/resolve/roster_resolver.py` · `team/materialize/assemble/manifest.py` · `team/materialize/render/{hands.yaml,emit.py,projector.py,cc/,codex/}` · `team/materialize/check/validate_roster.py`。
