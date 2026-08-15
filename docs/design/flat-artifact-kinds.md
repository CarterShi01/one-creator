---
doc: design
title: "flat-artifact-kinds — command/hook 升为一等 kind + capability-matrix 驱动的统一投影"
status: superseded
canon_ref: team-abstraction
adrs: ["0045", "0036", "0007", "0047", "0051", "0052", "0034"]
last_reconciled: "2026-08-08"
---

# flat-artifact-kinds — command/hook 升为一等 kind + capability-matrix 统一投影

> **历史文档，已由 2026-08-15 的 Agent 接口编译架构取代。** `command` 与 `hook` 已从 Team
> 核心 kind 中移出：前者由 `distribution/entrypoints/` 所有，后者由
> `distribution/lifecycle/` 所有。现行设计见
> [`agent-interface-compilation.md`](agent-interface-compilation.md)、
> [`team-core-protocol.md`](team-core-protocol.md) 与 [`install-architecture.md`](install-architecture.md)。
> 下文只保存历史推导，不可作为当前路径或 schema 的实现依据。

> **状态(2026-07-03 代码核验更正):已 LIVE on master,本文所述机制全部实现并接线。** `command`/`hook` 是一等 kind(`team/core/labels.yaml` 闭集 + `resources.yaml` 14 条 + `resources.schema.json` 专块);capability-matrix(`projection.emit`)在 `team/core/hands.yaml` 有数据、`team/materialize/compile/emit.py` 出 `emit_strategy`、`compile/cc/apply.sh`+`compile/codex/apply.sh` 分支消费、`validate_roster.py` 4g 规则 + selftest 守。**原"未合 master、等 review"横幅系严重漂移(实已 landed),已更正。** §7 的 Phase 0–4 迁移计划均已完成——留作历史,不再是待办。
> 本文取代同名提案(git 968043f)。provenance:derived_from `wshobson-agents`(capability-matrix)+ `mattpocock-skills`(invocation 分类学),见 `team/reference/sources.yaml`。
> **同域分工(canon: [team-meta-model](team-meta-model.md) team-abstraction)**:本文专注 command/hook kind 机制 + capability-matrix 深度;坐标系(selector/binding/A2A/IR)见 meta-model;core/ 声明协议 + labels 见 [team-core-protocol](team-core-protocol.md)。
> ⚠️ **文内 `render/`·`resolve/`·`assemble/`·`check/` 路径锚点全是重构前的旧名,这些目录今天一个都不存在。**
> 换算表(唯一来源 [`team-layout.md`](team-layout.md) §4):
> `resolve/`+`check/`+`assemble/` → **`team/materialize/model/`**;`render/`+`views/` → **`team/materialize/compile/`**。
> 另外**资源注册表已搬家**:`team/core/resources.yaml` → **`team/core/catalog.yaml`**(ADR 0099,
> 122 条,升级成全局 Capability Catalog,Team 只留 role/profile/binding)。
> 本章保留旧名是因为它记录的是**当时那次设计的推导**;读的时候按上表换算,别照着去找目录。

## 0. 一页结论

- **打平 = command / hook 收进和 skill/mcp/cc-plugin 同一套「注册表 → 解析 → Manifest IR → 投影/降级」管线**,用**声明式 capability-matrix** 替掉 `apply.sh` 里手写的 command/hook 特判。诉求不是"制造一致行为",是"消除现有的特判不一致"(提案 §2 reframe 保留)。
- **两决策(按 /goal「和参考项目一样」拍定)**:
  - **A**:command = **独立一等 `kind:command`**(wshobson 方向,非 mattpocock 的 `invocation` facet 收敛)。
  - **B**:hook 默认 **`tier:0` 全局货架**(plumbing,不逐角色绑;role/project scope 作范式预留)。
- **关键设计取舍(本文对提案 §9 的唯一实质修正)**:command/hook **不进 `RESOURCE_KINDS`(per-role 解析),按 hand-global 作用域解析**。理由见 §4——它们是**每手全局面/plumbing**,不是**每 subagent 能力**;硬塞进 per-role 解析会把它们泄进 subagent profile frontmatter = **制造新特判**,与打平初衷相反。"打平 = 同一注册表 + 同一 IR + 同一 matrix 投影器",**不等于**"同一解析作用域"(呼应提案 §2:打平 ≠ 每 kind 语义相同)。
- **入侵面**:新增 1 个薄模块(`render/emit.py`,决策层)+ 迁移文件位置(`render/commands/` → `core/commands/`;`render/hooks.yaml` 声明 → `resources.yaml`)+ 扩 3 个 enum/schema + 两个 `apply.sh` 的 command/hook 段**改数据源**(从 listdir/hooks.yaml → 注册表),执行代码几乎不动。核心解析/IR/投影器的既有契约**零破坏**。

---

## 1. 现状(读码勘察,file:line 锚点)

### 1.1 统一管线(skill/mcp/cc-plugin 已在其中)

```
core/resources.yaml(注册表:name+labels.kind+kind-specific 字段)   ← 单一真相源(ADR 0036)
  + core/skills/<name>.md(skill 的可移植 SKILL.md 本体)
        │  labels.kind ∈ {skill, mcp, cc-plugin}(闭集,labels.yaml:16)
        ▼
resolve/roster_resolver.py
  · RESOURCE_KINDS = ("skill","mcp","cc-plugin")           (roster_resolver.py:29)
  · resolve_resources(role) → {kind:[name]}  (per-role;bindings ∪ bind,就近覆盖)  (:236)
  · select_resources / resources_in_scope     (对称原语:同一 selector 跑在资源上)  (:459/:471)
        ▼
assemble/manifest.py
  · manifest_for_profile(role)  → IR(identity + resources{skills/plugins/toolsets/mcp})  (:68)
  · manifest_for_scope(project) → IR(无 identity,纯 resources)                          (:103)
  · _resources_block()  = skills/plugins/toolsets/mcp                                    (:44)
        ▼
render/projector.py  project(manifest, engine)  按 hands.yaml projection.projector 分流  (:197)
  · self  → OC 自投(Hermes=gen-profiles;CC 现行=cc/apply.sh)
  · ruler → 外部扇出(rules+skill+mcp);缺则 guard 降级
render/hands.yaml  每手投影描述符:projection.content{skills_dir,rules_file,mcp} + projection.ambient{supported,mechanism}
render/cc/apply.sh    CC 的 self 后端(写 agents/;★另特判 commands + hooks)
render/codex/apply.sh Codex 的 self 后端(写 AGENTS.md/agents.toml;★另特判 commands 降级 + hooks 降级)
```

### 1.2 command / hook —— 为何在管线之外(= 要打平的"特判")

- **command 源** = `render/commands/*.md`(frontmatter `description`/`argument-hint`/`surfaces:[cc,codex]`)。**不在 resources.yaml、不进 IR、不可被 selector 选中**。
  - CC:`cc/apply.sh:108-128` 直接 `listdir(render/commands)` → 按 frontmatter `surfaces` 含 `cc` → copy 到 `~/.claude/commands/`。
  - Codex:`codex/apply.sh:145-170` 按 `surfaces` 含 `codex` → 降级成 AGENTS.md 指针 + copy spec 到 `$CODEX_HOME/oc-commands/`。
- **hook 源** = `render/hooks.yaml`(平台中立 intent 注册表:`name/intent/file/scope/gate/matcher/enabled/desc`)。**不在 resources.yaml、全局**。
  - CC:`cc/apply.sh:130-174` `INTENT_TO_CC_EVENT` 映射 + copy `render/cc/hooks/<file>` → `~/.claude/hooks/oc-<name>.sh` + 幂等合并 settings.json。
  - Codex:`codex/apply.sh:140-143` 降级成 AGENTS.md standing 指令(遍历 `hooks.yaml`,只吐 desc)。

> 特判的代价:两个 adapter 各自硬编码"读哪个源、怎么 emit、怎么降级",数据源分散(listdir + hooks.yaml,不在注册表),**新增/校验 command/hook 无 as-code 覆盖**(validate_roster 看不见它们),也**不能被 selector/scope 统一处理**。

### 1.3 现有能力矩阵雏形(`hands.yaml projection`)

每手已声明(`render/hands.yaml`):
- `projection.content` = `{skills_dir, rules_file, mcp}` —— 内容各格原生位(= wshobson 的 `context_file_name` + emit target)。
- `projection.ambient` = `{supported, mechanism}` —— **已经是 hook 的 native/degrade 开关**(CC `supported:true` 装原生 hook;Codex `supported:false` 降级 AGENTS standing;Hermes `supported:true` = 原生 cron/background)。

**结论:capability-matrix 不用新建,`projection` 就是它的家。打平只需补 `command` 的 emit 策略这一格**(hook 的 native/degrade 已由 `ambient.supported` 表达)。

---

## 2. reference 佐证(两源,已勘察)

### 2.1 wshobson-agents — capability-matrix 转译器(蓝图)

`tools/adapters/capabilities.py:13-42` `@dataclass(frozen=True) Capability`:每 harness 一行 —— `skills_native/agents_native/commands_native/hooks/plugin_marketplace`(布尔原生位)+ `context_file_name/skill_body_max_bytes/tool_name_case/bare_model_aliases`(格式约束)。adapter 读 Capability → 原生 emit 或降级(`codex.py:442-503`:body >cap 切分溢出 `references/`、frontmatter 字段裁剪、tool 名/model 别名重映射、`sandbox_mode` 从 `tools:` 推断)。源 = authored-once markdown(`plugins/<p>/{agents,skills,commands}/`),`PluginSource/SkillSource/CommandSource` 三 dataclass 平级。

**对 OC 的意义**:OC 已有 Manifest IR + per-hand adapter(ADR 0036/0007),**不退回 wshobson 的 IR-less**。OC 只借**"capability-matrix 逐 kind 声明 emit/degrade"**这一个概念,落到既有 `hands.yaml projection`。wshobson 的 body-溢出 / model-别名 / tool-名重映射 = **微增量**(sources.yaml 已判"不值 ADR"),本文列为 §9 可选后续,不进 MVP。

### 2.2 mattpocock-skills — invocation 分类学(消歧规则)

`.agents/invocation.md`:`disable-model-invocation:true` = user-invoked(描述人面、零 context load、只人能敲);省略 = model-invoked(描述模型面带触发词、占 context、模型/人/别的 skill 可达)。组合律:user-invoked 可调 model-invoked,不可调 user-invoked。

**对 OC 的意义**:mattpocock 主张把 command **收敛**成 `invocation:user` 的 skill;OC 按决策 A 取**相反**方向(独立 kind),但**借其 invocation 语义做 skill↔command 消歧**(§3.2)。invocation 作为 **facet**(非新 kind)是廉价可加项,列 §9 后续,不进 MVP。

---

## 3. 目标架构:5 个平级 kind,一条管线,capability-matrix 驱动

### 3.1 五 kind 的 payload 差异(打平 ≠ 语义相同)

| kind | 可移植本体 | core/ 家 | 注册表 kind-specific 字段 | 默认 scope | 解析作用域 |
|---|---|---|---|---|---|
| **skill** | ✅ SKILL.md | `core/skills/`(已有) | —(license/metadata) | 角色可绑 / tier:0 | **per-role** |
| **mcp** | ❌(endpoint) | 无(注册表项) | transport/endpoint/identity | 角色可绑 / tier:0 | **per-role** |
| **cc-plugin** | ❌(marketplace 引用) | 无(注册表项) | license/url | 角色可绑 | **per-role** |
| **command**(新) | ✅ prompt.md | `core/commands/`(**新**) | argument_hint | **tier:0 控制面**(能力型可绑=预留) | **hand-global** |
| **hook**(新) | ❌(impl 每手) | 无(impl 留 `render/cc/hooks/`) | intent/gate/matcher/scope/enabled/file | **tier:0 全局**(决策 B) | **hand-global** |

**要点**:
- **command 像 skill**(有可移植 prompt 本体 → `core/commands/`);**hook 像 mcp/cc-plugin**(无可移植本体 —— impl 是每手的 CC bash,注册表只放中立声明 + 一个 `file` 指针,impl 留 `render/cc/hooks/`)。**故不为 hook 造 `core/hooks/` 本体目录**(修正提案 §6 表:hook 无可移植本体,与 mcp/cc-plugin 同类,不与 skill 同类)。
- 打平 = 五 kind **统一注册进 resources.yaml(kind + labels)+ 统一走同一 IR + 同一 capability-matrix 投影器**。payload/作用域差异是**声明的**(每 kind 一行 emit+degrade 规则),不是特判代码。

#### 3.1.1 物化的两种性质:内容搬运 vs 指针握手(为何 cc-plugin/mcp 无 `core/` 目录)

"物化"对不同 kind 是**两种本质不同的动作**——这是理解"为什么 cc-plugin/mcp 声明式、无本地目录"的关键:

| 性质 | kind | 物化 = 做什么 | OC 存不存副本 |
|---|---|---|---|
| **内容搬运** | skill / command | OC 把**可移植本体** copy 进手的原生位(`.claude/skills/`、`.claude/commands/`) | ✅ 存(`core/` 有本体) |
| **指针握手** | **cc-plugin / mcp** | OC **不搬内容**,只把声明指针递给手的**原生包管理器/连接器**,真正的下载与生效在手侧、从**源仓库/endpoint** | ❌ 零副本(无 `core/`) |
| (居中) | hook | 声明进注册表(指针),但 CC impl 脚本 copy 进 `~/.claude/hooks/`(内容搬运,只是 impl 是每手件、非可移植) | 半:声明是指针,impl 是每手本体 |

**cc-plugin 的"指针握手"具体两形态**(均 OC 零副本、从源生效):
1. **配置模型**(hands.yaml `config.applied` 记的):把声明写进手 `settings.json`(`enabledPlugins` + `extraKnownMarketplaces`)→ CC 启动时自己从 marketplace 源装。
2. **CLI 模型**(install-team.sh 实际走的,躲 settings 合并 bug #27247/#17832):OC 显式跑 `claude plugin marketplace add <repo>` + `claude plugin install <slug>@<market>` 到 profile config dir。

> 一句话:**cc-plugin = 声明式引用,OC 零内容物化;"物化"退化成一个薄薄的"把声明递给手原生包管理器"的握手,下载与生效都在手侧、从源仓库。** 这就是它与 mcp 同列"无 `core/` 目录"、而 skill/command 有本体目录的根本原因。mcp 同理(握手 = 注册 endpoint,不搬 server 代码)。

### 3.2 skill ↔ command 消歧(借 mattpocock invocation 语义)

command 与 skill 同 species(都是模型面 prompt)。区分靠**触发轴**:
- **command = 用户打的编排入口**(人决定何时敲,prompt 只在敲时进上下文;= mattpocock user-invoked)。
- **skill = 模型可达的复用纪律**(按 description 自动加载;= model-invoked)。
- 两者都想要 → 它是 **command**,内部指向 skill(user→model 组合律)。
- 落点:`/work //team //learn //brain` → `kind:command` + `tier:0`(控制面全局)。能力型可绑 command(如 grill-me)= 结构上支持(§4 留门),MVP 不落。

### 3.3 hook 的本质(species 不同)

hook = **harness 面事件自动化**(确定性,harness 跑,非模型内容)。与 command/skill(模型面)**species 不同**。故:
- hook 默认 `tier:0`(决策 B),`nature: plumbing`(备注);tier:0 对 hook 取"全局 scope"义,不取"能力"义(提案 §8 张力表)。
- 唯一要守的纪律:kind 语义分清「能力 kind(skill/mcp/cc-plugin/command)」vs「plumbing kind(hook)」,别让"模型能干什么"和"harness 自动做什么"糊在一起 —— 用 `nature` 备注即可。

---

## 4. 关键取舍:command/hook 走 hand-global 解析,不进 RESOURCE_KINDS

### 4.1 问题

提案 §9 wave-1 说"`RESOURCE_KINDS` 加 command/hook"。但 `RESOURCE_KINDS` 驱动的是 **`resolve_resources(role)` = per-role subagent profile 解析**(roster_resolver.py:264;结果经 `role_view` → `cc/apply.sh` 写进 `agents/<role>.md` frontmatter,per-subagent)。

若把 command/hook 塞进 `RESOURCE_KINDS`:
- `resolve_resources` 会把它们算进每个角色 → `role_view` / manifest_for_profile 携带 → **cc/apply.sh 会把 command/hook 写进 subagent frontmatter**(错:command/hook 是**每手全局**装的,不是 per-subagent);
- 要避免泄漏,就得在 apply.sh 里**加过滤特判** —— 制造新特判,与打平初衷相反。

### 4.2 结论

command/hook 是**每手全局面/plumbing**,天然作用域 = **hand-global**(装一次,全手可见),不是 per-subagent 能力。所以:

- **skill/mcp/cc-plugin** 走 **per-role** 解析(`RESOURCE_KINDS` / `resolve_resources`)—— 它们是每 subagent 能力,不变。
- **command/hook** 走 **hand-global** 解析 —— 复用**已存在**的对称原语 `resources_in_scope(hand=<hand>)`(roster_resolver.py:471),加 kind 过滤即可。**不动 `RESOURCE_KINDS`、不动 `resolve_resources`、不动 `role_view`、不动 per-role profile 线** = 零破坏既有契约。

**"打平"守住的**:同一注册表(resources.yaml)、同一 IR(Manifest)、同一 capability-matrix 投影器。**"打平"不强求的**:同一解析作用域 —— 每 kind 在**它天然的作用域**解析(skill 每角色 / command·hook 每手),正是提案 §2 "打平 ≠ 每 kind 语义相同"的落地。

### 4.3 能力型 command 的门(预留,不落)

决策 A 提到能力型 command(grill-me)可绑角色。结构上:hand-global 解析器可后续扩成"先取 hand-global tier:0,再叠 per-role 绑定的 command"。MVP 只做 hand-global tier:0(现有 4 个控制面命令全是),能力型可绑 = §9 后续。注册表/labels/selector 已天然支持(command 资源可带 `division`/角色 selector),只差解析器多读一层 —— 不阻断。

---

## 5. 目标数据结构

### 5.1 注册表(`core/resources.yaml`)新增条目形态

> **payload 放置(opt-B 收敛,2026-07-01)**:kind-exclusive 机制字段收进以 **kind 名**为键的嵌套块(`command:{...}` / `hook:{...}` / `mcp:{...}`),**不平铺顶层信封**;跨-kind 共享标准(`license`)留顶层。`load_resources` 回升块内字段到 `r[field]`(非持久),消费者读法不变。详见 [`team-core-protocol.md`](team-core-protocol.md) §2。

command(4 条,tier:0):
```yaml
- name: work
  labels: {kind: command, hand: '*', project: '*', tier: 0}
  description: "OC 工作模式(看板/卡):/work 领卡执行 · /work plan 拆卡落板 · /work <卡号> 干指定卡"
  command: {argument-hint: "[plan [<orchestrator>] <目标> | <卡号> | [n] [project]]"}   # 逐字对齐 CC
  metadata: {nature: capability}
```
- `hand:'*'` = 提供给所有手;**哪个手真装/降级/跳过由 capability-matrix 决定**(取代旧 `surfaces` —— surfaces 是"没有 matrix 时的替身",打平后由 `hand` label + matrix 表达,frontmatter `surfaces` 退役)。
- 本体 `core/commands/<name>.md`(移自 `render/commands/`),保留 CC slash 所需 frontmatter(`description`/`argument-hint`)。

hook(~10 条,tier:0):
```yaml
- name: session-start
  labels: {kind: hook, hand: '*', project: '*', tier: 0}
  description: "开场 surface 我的队列 + 跨机声明漂移自检(ADR 0013)"
  hook: {intent: session-start, file: session-start.sh, gate: oc-board-live}   # matcher/scope/enabled 选填
  metadata: {nature: plumbing}
```
- 中立声明(`hook` 块)进注册表;**impl `render/cc/hooks/*.sh` 留原地**(per-hand 实现件,非可移植本体)。
- `render/hooks.yaml` **退役**(内容迁入 resources.yaml);其 intent 词汇 + gate 语义 + CC 事件映射说明**迁入 `hands.yaml` capability-matrix 段**(就近文档)。

### 5.2 capability-matrix(`hands.yaml projection.emit`,新增一格)

每手 `projection` 补 `emit`(command 的 native/degrade/skip;hook 沿用 `ambient.supported` 派生,亦可显式对齐):
```yaml
# CC
projection:
  content: {skills_dir: ".claude/skills/", rules_file: "CLAUDE.md", mcp: "native"}
  ambient: {supported: true, mechanism: "cc-hooks(...)"}       # = hook: native
  emit:
    command: native       # → ~/.claude/commands/<name>.md
    hook: native          # (= ambient.supported;显式列出求 uniform)
    # 微增量(§9,可选):skill_body_max: 0 / tool_name_case: CamelCase / model_alias: bare
# Codex
  emit: {command: degrade, hook: degrade}   # command→AGENTS 指针+oc-commands/;hook→AGENTS standing
# Hermes
  emit: {command: skip, hook: skip}         # 动词在 Hermes 原生;hook=原生 cron/background,OC 投影器不投
```

### 5.3 Manifest IR(`_resources_block` 扩 + 新 `manifest_for_hand`)

- `_resources_block(...)` 加 `commands: []` / `hooks: []`(默认空;profile/scope 线保持空 → schema uniform,既有断言不破)。
- 新 `manifest_for_hand(hand, roster, registry)`:`line:"hand"`,`identity:None`,`resources.commands/hooks` 由 `emit.py` 从注册表按 hand-global 填充。这是 command/hook 打平进 IR 的载体。

### 5.4 决策层薄模块(`render/emit.py`,新增 ~120 行)

hand-neutral 决策层(单一"什么 + 何策略"真相):
- `commands_for_hand(hand, registry)` → hand-global command 资源列表(`resources_in_scope(hand)` ∩ kind==command)。
- `hooks_for_hand(hand, registry)` → hand-global hook 资源列表(∩ kind==hook,`enabled != false`)。
- `emit_strategy(hand, kind)` → 读 `hands.yaml projection.emit`(hook 缺则派生自 `ambient.supported`)→ `'native'|'degrade'|'skip'`。

**平台机制留在各 adapter**(守 apply.sh 头部不变式"加一路平台 = 它的 adapter 自己决定怎么实现"):emit.py 只给"清单 + 策略",`cc/apply.sh` 执行 native emit(既有代码),`codex/apply.sh` 执行 degrade(既有代码)。

---

## 6. 数据流(打平后)

```
core/resources.yaml(skill/mcp/cc-plugin/command/hook 五 kind 一注册表)
  + core/skills/*.md + core/commands/*.md + render/cc/hooks/*.sh(hook per-hand impl)
        │
        ├─ per-role:   resolve_resources(role)  → skill/mcp/cc-plugin  → manifest_for_profile → agents/<role>.md   [不变]
        └─ hand-global: emit.py.{commands,hooks}_for_hand(hand) → manifest_for_hand → 各 adapter 按 emit_strategy:
                                                                           · native  → cc/apply.sh emit(既有执行代码,数据源改注册表)
                                                                           · degrade → codex/apply.sh emit(既有执行代码,数据源改注册表)
                                                                           · skip    → hermes 不投
        ▼
validate_roster:五 kind 统一覆盖(域/孤儿/本体存在)
```

---

## 7. 迁移波次(= 实施阶段)

- **Phase 0**:本设计文档(done)。
- **Phase 1 — enum + 注册表迁移**:
  1. `labels.yaml` `kind.values` += `command, hook`。
  2. `render/commands/*.md` → `core/commands/*.md`(去 frontmatter `surfaces`)。
  3. `resources.yaml` 加 4 command + ~10 hook 条目(kind+labels.tier:0 + kind-specific 字段)。
  4. `render/hooks.yaml` 退役(内容入注册表;词汇/映射注释迁 `hands.yaml`)。
  5. `resources.schema.json` 加 command/hook 字段(`argument_hint`;`intent/gate/matcher/scope/enabled/file`)。
- **Phase 2 — 解析器 + IR**:`render/emit.py`(3 函数);`manifest.py` `_resources_block` 扩 + `manifest_for_hand`;`manifest.schema.json` 加 commands/hooks。
- **Phase 3 — capability-matrix + adapter**:`hands.yaml` 每手 `projection.emit`;`cc/apply.sh` command/hook 段改从 `emit.py` 取清单 + 按 `emit_strategy` 分流;`codex/apply.sh` 同理(degrade)。
- **Phase 4 — 校验 + 测试**:`validate_roster` 新规则(§8);更新 selftest(roster_resolver/manifest/projector)+ 新 `emit` selftest;跑全套;更新 `team-layout.md` §3/§4 与本 provenance。

---

## 8. as-code 一致性不变式(`validate_roster` 增补)

- **域(4b2 复用)**:`labels.yaml` kind 加 command/hook 后,闭集值域自动覆盖 —— typo 即红。
- **孤儿(4d 复用)**:command/hook 均 `tier:0` → 现有 tier:0 豁免直接覆盖(ADR 0051)。能力型可绑 command 落地时才需绑定检查。
- **hand-fused(4c 复用)**:command/hook 无 `cc-`/`codex-` 前缀 → `hand:'*'` 合法,现有规则不误伤。
- **新规则 4g — flat-kind 本体存在**:`kind==command` ⇒ `core/commands/<name>.md` 存在;`kind==hook` ⇒ `intent ∈` 词汇 且(该手 emit=native 时)`render/cc/hooks/<file>` 存在。漂移即红。
- **`_known_skills` 不动**;`emit.py` 的清单函数供 validate 复用(hook `file` 悬空检测)。

---

## 9. 明确不做 / 后续(保 MVP 最小入侵)

- **wshobson 微增量**(model 别名 / tool 名重映射 / skill body 溢出 references/):sources.yaml 已判"不值 ADR"。落 `hands.yaml projection.emit` 的 transform 目录(`skill_body_max`/`tool_name_case`/`model_alias`),Phase 3 结构已留位,**MVP 不实现**。
- **mattpocock `invocation:user|model` facet**:廉价可加的 skill/command 属性(影响 description 面 + context load)。MVP 用决策 A 的 kind 分离已够消歧,facet 留后续。
- **能力型可绑 command**(grill-me 类):§4.3 已留门,MVP 只 hand-global tier:0。
- **hook role/project scope**:hooks.yaml 本有预留字段;MVP 只物化 global(现状 adapter 亦然)。

---

## 10. 关联

- **ADR**:0045(kind 收敛 = 边界起点,加 kind 须论证不撞收敛精神:command/hook 是**真·可分发/可声明面**,非引擎默认工具面,故合收敛精神)· 0036(Manifest IR)· 0007(projector/adapter)· 0047(顶层信封 vs metadata:kind-specific 字段沿 mcp/plugin 既有惯例上顶层,OC 分类进 labels)· 0051(tier:0 全局货架)· 0052(reference provenance)· 0034(元模型 v2 / selector)。
- **学习源**:`wshobson-agents`(capability-matrix)· `mattpocock-skills`(invocation 分类学),见 `team/reference/sources.yaml`。
- **代码锚点**:`team/core/labels.yaml:16` · `team/core/catalog.yaml` · `team/core/catalog.schema.json` · `team/materialize/resolve/roster_resolver.py:29/:471` · `team/materialize/assemble/manifest.py:44/:68/:103` · `team/materialize/model/manifest.schema.json` · `team/core/hands.yaml`(projection)· `team/materialize/compile/emit.py`· `team/core/commands/`· ~~`team/materialize/render/hooks.yaml`~~(已退役)· `team/materialize/render/cc/apply.sh:108-190` · `team/materialize/render/codex/apply.sh:140-170` · `team/materialize/model/validate_roster.py`。

## 11. 下一步

Phase 1→4 依序实施(本分支)。全绿后:起草 ADR「command/hook 升一等 kind + capability-matrix 驱动统一投影(吸收 apply.sh 特判)」+ 更新 `team-layout.md`。**代码不合 master,等创始人 review。**
