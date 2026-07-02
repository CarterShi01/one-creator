---
doc: design
title: "team/ 顶层目录设计 — 一源 + 确定性编译器(materialize)+ team-builder 治理工具箱(team-ops)+ 验证(目标态布局 + 落地波次)"
status: current
adrs: ["0016", "0034", "0036", "0047", "0048", "0021", "0039"]
last_reconciled: "2026-07-01"
---

# team/ 顶层目录设计

> **本章 = team/ 文件级目录结构的单一真相源(目标态)+ 高层迁移策略。** 回答:① team/ 顶层为什么这么分(设计模式);② 每个现状文件归到哪(附录 A 完整映射);③ 高层迁移波次(§6)。
> 概念骨架见 [`team-paradigm.md`](team-paradigm.md) / [`resource-model.md`](resource-model.md) / [`team-meta-model.md`](team-meta-model.md);本章是它们在**目录结构**上的投影。
>
> ⚠️ **状态:目标态设计,落地未做。** 代码现状仍是扁平 `team/scripts` + `team/bridge` + `team/learn` + `team/discuss`。本章是**迁移契约**,不是现状描述。
> **详细 per-file 实施计划是后续单独交付物**——待另一条 session 的 core 重构收口、master 更新后,基于最新代码出(§6 只给高层波次)。
> 注:`scripts/roster_v2.py` 已在并行 session 改名 `roster_resolver.py`(对上 `resolve/` 阶段),本章统一用新名。

## 0. 一页结论

- **顶层 = 一源 + 三类异质关注点(不强求对称)**:`core(源)`· `materialize(确定性编译器:core→手)`· `team-ops(team-builder agent 的治理工具箱)`· `eval(交付物验证)`。
  对应标准模式:**Ports & Adapters**(core=domain,每只手=输出适配器)叠 **Compiler pipeline**(source→IR→per-hand backend);`team-ops` 不是编译器阶段,是**一个 agent(team-builder)经 MCP 调的治理工具箱**,性质不同,故不并入 materialize、不强求动词对称。
- **materialize 内部 = 一条命名为处理流程的流水线**:`resolve → check → assemble → render → install`(+ `views` 旁路)。
- **team-ops 保持原身份**:治理角度 / 9 步生命链路 / 经 `team-ops-mcp` 绑 `team-builder` profile。本次重组**不碰它**,只把 L3 反向摄取(promote/import)收为它 pipeline 的一个 sourcing 站(doc 既有定位 = "team-builder 摄取链")。`eval` 同样保留原名原构。
- **边界**:`team/` = as-code 设计时;`brain-mcp/` = 运行时。学习闭环(reflux deposit→记忆→Hermes 炼 skill)/ squad / bridge worker **都不在 team**。
- **组织铁律**:新文件先问"它属于源生命周期哪一段(声明/物化/验证),还是 team-builder 的治理动作";答不出 = **不属于 team**(运行时→brain-mcp;底座→infra;外部件→reference)。**永远不再有名叫 `scripts` 的筐。**

---

## 1. 边界:team/ ↔ brain-mcp/(读码得出的硬事实)

`brain-mcp/server.py` 是瘦 MCP 装配器;`team_tools.py` **直接 `import roster_resolver` 读 `team/core/roster.yaml`**。这条跨子系统 import 揭示了真正的边界:

| | **team/** | **brain-mcp/** |
|---|---|---|
| 是什么 | as-code 编写态:声明团队 + 物化成手 + 演化 | 运行时控制面:手经 MCP 调的意图(work/team/learn/squad)+ 运行态 |
| 生命周期 | git / 设计时 | 进程 / 运行时 |
| 谁拥有 source | ✅ `core/` 唯一真相源 | ❌ 只**读** roster(import `resolve/roster_resolver.py`) |
| 学习闭环(reflux deposit→记忆→Hermes 炼 skill) | ❌ | ✅ `reflux.py` / `learn_api.py` |
| 运行态(squad / bridge worker / projects 注册) | ❌ | ✅ `squad_api` / `bridge.py` / `projects_registry` |

> **关键依赖**:`resolve/roster_resolver.py`(= `scripts/roster_resolver.py`,曾名 `roster_v2.py`)是 **team 编译器 + brain-mcp 运行时**两边共享的模型库。它是迁移里**唯一真正危险的依赖**(§6 波次 6d 用 shim 兜)。
> **`core/` 路径稳定**:brain-mcp 读 `core/roster.yaml`;本次重组 **core/ 一个字节不动**(上周 Step1-4 刚归位),故 brain-mcp 的 roster 读路径不受影响。

---

## 2. 设计模式:一源 + 确定性编译器 + agent 治理工具箱(异质,不强求对称)

team/ 本质 = 一份**平台无关的声明源**(core),被一个**确定性编译器**(materialize)投到多手,被一个 **agent 的治理工具箱**(team-ops)演化,被一道**验证闸**(eval)把关。这四块**性质不同**,不强求成一组对称动词:

```
                     ┌─────────── team-ops(team-builder agent 的治理工具箱,经 MCP)──────────┐
                     │  9 步生命链路:咨询→搜外部→评估→vet→[ingest 摄取]→装→整评→替换/合并/下线  │
                     ▼                                                                      │
   ┌────────┐   materialize(确定性编译器,无 agent)                                          │
   │  core  │ ──── resolve → check → assemble → render → install ───▶  运行的手 ──────────────┘
   │ (源)   │                                                          │
   └────────┘ ◀──────────────── eval(交付物独立核验)◀──────────────────┘
```

- **core = domain / source of truth**:纯声明,不依赖任何手。
- **materialize = 确定性编译器**(Ports & Adapters 的输出适配器 + Compiler 的 frontend→IR→backend)。机器/CI 跑,无 agent。
- **team-ops = team-builder agent 的治理工具箱**:9 步生命链路 + 治理闭环,经 `team-ops-mcp` 暴露成 typed 工具给 `team-builder` profile 调。**性质 = 给一个 agent 用的工具**,不是编译器阶段 → 不并入 materialize、保留原身份。其中 **ingest 站** = 把学习候选/手商店能力**有门**摄取回 core(Mode B→A 上匝道,L3)。
- **eval = 验证闸**:交付物独立真值核验(测工作,与 team-ops 的"测团队"正交)。

你前几轮的洞察落进此模式:**compiler 与 bridge 是同一条物化流水线的 frontend / per-hand backend**(故合并进 `materialize`);**`materialize`(机械编译)与 `team-ops`(agent 治理)是两种东西**,不强求对称;**学习闭环(reflux)出 team 回 brain**,team-ops 只经 ingest 站接收其产出 —— 故不混。

### 2.1 三者正交:各答一个不同问题(读码定性 2026-07-01)

`materialize` / `team-ops` / `eval` 不是同一件事的三段,是**三条正交轴**——**对象不同、时机不同、要不要 LLM 不同**。判一个文件属谁,就问它在答哪个问题:

| 层 | 唯一提问 | 对象 | 时机 | LLM? |
|---|---|---|---|---|
| **materialize** | 「把 core 声明**翻译并装配**成手,对不对?」 | 声明 → 手 | 改 roster/resources 时(CI/机器) | **零** |
| **team-ops** | 「这支**队伍设计**得对不对、该加/改/并谁?」 | 团队本身 | 人 / team-builder 驱动 | **重度**(routing/equip) |
| **eval** | 「这次**任务执行**得对不对?」 | 一次交付 | 任务跑完后 | **零**(客观真值源) |

三条两两的**分界测试**(读码得出,可当 reviewer 判据):

- **materialize ↔ team-ops** —— 看**谁 orchestrate 谁**。team-ops 的 `pipeline/apply/apply.sh` *调用* `materialize/render/hermes/gen-profiles.py` + `materialize/install/install-team.sh`,这是 **controller→compiler**:治理层编排编译层,编译逻辑本体全在 materialize。**materialize 里没有一个 LLM 调用、没有一处发现/评估/摄取动作**;team-ops 里也没有任何物化逻辑(只 import/subprocess 调 materialize 产物)。
- **team-ops ↔ eval** —— 看**对象是队还是活**(即既有说法「测团队 vs 测工作」)。`team-ops/measure/routing/score_native.py` 用 LLM 探针测路由准确率+混淆矩阵 = roster **设计质量**,喂 STEWARDSHIP 的合并/磨描述动作;`eval/validators/*` 用退出码/gh CI/gitleaks/fixture 测**某只手这次干得对不对**,零 LLM。`score_native` 永不看某个 PR 的 CI,`qa.sh` 永不碰 roster schema。
- **materialize/check ↔ 两者** —— `check/validate_roster.py` = **静态 as-code 不变式**(schema/悬空引用/环),阻塞式 CI 门,只看 `roster.yaml` **结构**;与 eval(运行时交付)、team-ops/measure(内容质量启发,非阻塞)不同轴。同一个 roster 被两处看,但问的问题不同(结构合法 vs 描述够不够区分),**互补不重叠**。

> **一句话**:分界不靠目录名对齐,靠"答哪个问题"。**声明→手(零 LLM,机械)= materialize · 设计队伍(LLM,治理)= team-ops · 验交付(零 LLM,真值)= eval**。

### 2.2 入向学习:`reference/` 的四面(反投影三正交轴,ADR 0052 · 定性 2026-07-01)

§2.1 三条轴是**出向**(把 core 造成手、评交付)。`reference/`(只挖不跑的外部 OSS)是**入向**——从社区学东西回 team。关键洞察:**入向学习 = 把每个源按『产出落到哪个平面』分流**,而"哪些平面"正是三正交轴的**入向投影 + core**。落成**四面**(`sources.yaml` 的 `mined_for`,一源可多面):

| 面 | 挖什么 | 落哪(平面) | 闭合方式 | webui 能完成? |
|---|---|---|---|---|
| **resource** | 资源公民(role/skill/mcp/cc-plugin) | **core** | 自助闭环:team-ops evaluate/vet → HITL ingest → materialize install | ✅ 能(数据面) |
| **team-ops-method** | 团队构建方法论(9 步链路/评估) | team-ops(改代码) | 只提案:出 ADR → 人审 → CC 改 `team-ops/` | ❌ 提案 |
| **materialize-method** | 更统一/抽象的物化编译 | materialize(改代码) | 只提案:出 ADR → 人审 → CC 改 `materialize/` | ❌ 提案 |
| **eval-method** | 更好的交付真值预言机/validator | eval(改代码) | 只提案:出 ADR → 人审 → CC 改 `eval/validators/` | ❌ 提案 |

**闭环 vs 开环的第一性根因 = 学习产物是「数据」还是「代码」**:
- `resource` 产出**数据**(as-code 公民)。现有 `team-ops pipeline + materialize` 管道天生吃它 → **自助闭环**,创始人只在 webui 点头(HITL),不碰一行 pipeline 代码。
- 三个 `-method` 产出**机制**(管道本身的流程/编译/预言机)。没有数据入口能改机制,改它 = 重写子系统代码 → **只能出 ADR 建议**,交 CC 实现。

> **判据一句话:webui 能不能完成 = 学习产物是「数据(as-code 公民)」还是「代码(管道机制)」。** 前者自助闭环(resource),后者提案开环(三 `-method`)。

**命名不对称是刻意的**:四面 = 1 个名词(`resource`)+ 3 个 `-method`。这个不对称**本身编码了上面的判据**——唯一的名词面是数据面(自助),三个 `-method` 是机制面(提案);强行凑对称会把这个关键区分抹掉。

**派生不变式(`validate_roster` 规则 4f,CI 强制)**:`face=resource ⇒ 自助闭环(可带 kinds)`;`face=*-method ⇒ 只提案(不得带 kinds)`。完成模式由 `face` **派生、不落库**(无可漂移的存储),validator 只守结构:合法 face 枚举 + `kinds` 仅 `resource` 面。

**每源一个 miner skill**(`team/core/skills/learn-from-<id>.md`):按命中面分节沉淀"搜索方法 + 融合方法 + 历次决策/坑"(骨架见 `team/reference/reference-miner-template.md`)。产出带 `provenance.derived_from=<id>`(4e FK 校验)。

---

## 3. 顶层目录(目标态)

```
team/                    # team-as-code · 一源 + 确定性编译器 + agent 治理工具箱 + 验证
├── core/                # 源        唯一手写真相源:roster/roles/resources/skills(+schema)   [不依赖任何人]
├── materialize/         # 物化      core → 运行的手(确定性编译,多目标;原 scripts + bridge 物化部分)
├── team-ops/            # 治理      team-builder agent 的 9 步生命链路 + 治理闭环(原名原构,保持)
│   ├── pipeline/        #     生命链路:discover→evaluate→vet→**ingest**→apply
│   │   └── ingest/      #       (新增一站)反向摄取(有门 B→A):promote-learned[源A] + reverse-import[源B] + learn-skill(写盘)
│   ├── measure/         #     治理闭环度量:路由遥测 / 混淆矩阵 / checkup / methodology(原 routing+checkup+methodology)
│   ├── recommend/       #     咨询/推荐引擎(读模型不写):equip(/team equip) + resource_pk(资源 PK)
│   └── mcp/             #     team-ops-mcp:把 pipeline 暴露成 typed 工具给 team-builder profile
├── eval/                # 验证      交付物独立真值核验(测工作;原名原构,保持)
│   └── validators/      #     dev / qa / security / mongolist 真值预言机
├── reference/           #   外部 OSS(submodule,只挖不跑)
├── docs/                #   操作面文档(架构真相在 repo docs/design/)
└── .gen/                #   materialize 的输出产物(勿手编)
```

顶层读起来:**core 在中心,materialize(机械编译器)往外投到手,team-ops(team-builder 的治理工具箱)演化它,eval 把关。** 四块异质,不强求对称。

---

## 4. materialize/ 内部 = 命名为处理流程的流水线

物化的处理流程 = ADR 0036 三段式(substrate→manifest→projector)加首尾。子目录**直接就是阶段名(动作动词)**,不撞"项目"、不堆黑话:

```
materialize/            物化(core → 运行的手)
├── resolve/    ① 解析   读 core → selector/绑定解析成模型      (roster_resolver + oc_paths;brain-mcp 也 import 这层)
├── check/      ② 校验   一致性闸(声明↔现实漂移即红)          (validate_roster + check_doc_drift)
├── assemble/   ③ 组装   平台无关 IR(ADR 0036 中段)            (manifest.py + manifest.schema.json)
├── render/     ④ 渲染   per-hand 后端(加手=加子目录)          (dispatch.sh + projector.py + hands.yaml + emit.py +
│                                                              cc/ codex/ hermes/;command/hook 一等 kind 见 flat-artifact-kinds.md、§5.3)
├── install/    ⑤ 部署   推到运行实例                          (install-team.sh + oc-init.sh)
└── views/         (旁路) 派生只读视图                          (gen-team / gen-portal-view / gen-roster-view / gen-handoff-roles)
```

**读起来一句话**:`resolve(解析)→ check(校验)→ assemble(组装 IR)→ render(渲染各手)→ install(部署)`。五个全是动作动词,顺读即数据从 core 流到手上的处理流程。

命名取舍:
- **`render/`**(取代"投影/project"):`project` 在本库必被读成"项目/slug",撞概念;`render` 准确(把中性 IR **渲染**成各手原生件)且不歧义。备选 `adapters/`(忠于代码原词"CC 平台 adapter / materialize_codex",合 Ports & Adapters)。
- **`assemble/`**(取代"manifest"):`manifest` 是产物名+术语;阶段目录用动作 `assemble`(把解析结果**组装**成统一 IR)。`manifest.py`/`manifest.schema.json` 文件名保留(它们是产物)。
- **`resolve/`**(取代"lib/model"):说"干什么"(解析 roster 的 selector/绑定),不是模糊的"库"。
- `render/` 里那个 kind×hand 装插件的 `materialize.py` 迁时改名 `render/plugins.py`,免和顶层 `materialize/` 回声。

---

## 5. 解散 / 迁出清单(按 owner 归位,不按关键词)

### 5.1 `team/learn/` 整目录解散 —— 三层属三个子系统

learn 不是 team 的一个层,是横跨**手 / 大脑 / team** 三子系统的一条环(见 [`learning-lines.md`](learning-lines.md)):

| 层 | 文件 | 真正 owner | 落哪 |
|---|---|---|---|
| **L1 手命令** | `/learn` spec | 手侧命令面(=控制面命令,见 §5.3) | 本体→`core/commands`(kind:command,flat-artifact-kinds);per-hand 糖→`render/<hand>` |
| **L2 学习闭环** | `oc-reflux-reflect.py` | **大脑 Hermes(不属于 team)** | **迁出 → brain-mcp/**(回 `reflux.py`/`learn_api.py` 身边) |
| **L3 反向摄取** | `promote-learned.py` `reverse-import.py` `learn-skill.py` | team-builder 摄取链 | `team-ops/pipeline/ingest/`(team-ops 既有 pipeline 加一站) |

连接三层的是**交接物**:候选区 `hermes-home/projects/<role>/skills`(脑↔team)→ 经有门 promote → 资源中心 `core/`。**环用文档讲清,代码各归其主,不物理堆一起。**

### 5.3 那 4 个控制面命令(/brain //team //work //learn)三层拆解(team-paradigm §7)

> ⚠️ **已被 [`flat-artifact-kinds.md`](flat-artifact-kinds.md) 修订(2026-07-01,分支 flat-artifact-kinds)**:command **不再折进 `core/skills`**,而是**升为独立一等 `kind:command`**(wshobson 方向)——本体住 **`core/commands/<name>.md`**、登记进 `resources.yaml`(kind:command + hand + tier:0 + argument_hint)、hand-global 解析(`render/emit.py`)、投影策略由 `hands.yaml` capability-matrix(`projection.emit.command`)决定。hook 同样升为 `kind:hook`(声明入 resources.yaml,impl 留 `render/cc/hooks/`,`render/hooks.yaml` 退役)。下表的"命令 procedure→core/skills"一行以 flat-artifact-kinds 为准。

slash 命令 = CC 糖,**实质 = brain-mcp 工具 + 可移植 procedure**。故不全塞 brain-mcp,而是:

| 部分 | 落哪 | 说明 |
|---|---|---|
| 链接本身(work_*/team_*/squad_*/learn_deposit/recall_* 工具) | **brain-mcp**(底座) | 运行时端点,不进 roster、不打 project 标签 |
| 命令的可移植 procedure(本体) | **`core/commands/`**(kind:command,flat-artifact-kinds) | 登记进 `resources.yaml`(hand:'*' + tier:0 + argument_hint);`project:'*'` 全局作用域 |
| per-hand slash 糖 + brain-mcp 注册 | **`materialize/render/<hand>/`** | CC 的 `.md` slash(native)/ Codex 的 AGENTS.md 指针(degrade),由 capability-matrix 分流;apply.sh 已做 `claude mcp add` |

> **判据**:`project` 标签 = **作用域(谁得到它)**,非**出身(谁造的)**。系统级命令作用域 = 全局 `*`;"归 one-creator"体现在**源住 one-creator/core/commands**(出身),不体现在 project 标签。

### 5.2 其余归位

| 现状 | 去向 | 理由 |
|---|---|---|
| `team/discuss/oc-discuss.py` | 待确认:脑侧运行引擎→brain-mcp / 手侧脚本→render/commands | `/team discuss` 是 /team 子命令(手侧),非顶层 ⚠️**迁前先读 oc-discuss.py 定性** |
| `team/schema/manifest.schema.json` | `materialize/assemble/` | schema 跟着它描述的件走(IR 件) |
| `team/schema/roster.example.yaml` | `core/` 旁 | roster 示例属源层;`team/schema/` 溶解 |
| `team/scripts/{cc,oc-cc,cc-headless-guard}.sh` | `materialize/render/cc/` | CC 手运行时/成本闸,属该手 adapter |
| `team/scripts/project-workspace-shared.sh` | **删** | 退役 shim(职责进 `brain-mcp/projects_sync.py`)|
| 顶层 `README.md` | 重写 | 已严重漂移(还写 roster.yaml 在顶层);写入 §0 组织铁律 |
| external_bridge | 留 brain-mcp + render/README 一个文档指针 | 运行时(实体在 `brain-mcp/bridge.py`),非编译流水线 |

---

## 6. 迁移策略(高层波次)

> **本节只给高层波次(顺序 / 风险 / 何时可做);详细 per-file 实施计划(逐文件改哪行、import 改动、CI paths 同步、验收脚本)是后续单独交付物——待 master 收口后基于最新代码出。**

按"耦合度从低到高"排,低风险先摘。**core/ 不动**故风险远小于"动核心"。

| 波次 | 动作 | 风险 | 碰 import | 何时可做 |
|---|---|---|---|---|
| **0 预备** | worktree 开干(避开 core session);确认 CI 套件=回归网 | 0 | — | 现在 |
| **1 纯清理** | 删 `project-workspace-shared.sh`;`cc.sh/oc-cc.sh/cc-headless-guard.sh` → `materialize/render/cc/` | 极低 | 否 | 现在 |
| **2 schema 归位** | `manifest.schema`→`materialize/assemble/`;`roster.example`→`core/`;删 `team/schema/` | 低 | 1 处(manifest.py 读 schema 路径) | 现在 |
| **3 迁出 L2** | `oc-reflux-reflect.py` → brain-mcp/;改 cron wrapper 路径 | 低 | 否 | 现在 |
| **4 learn/ 解散** | `promote/reverse-import/learn-skill` → `team-ops/pipeline/ingest/`(既有 pipeline 加一站);改 `/learn` spec + learning-lines.md 指针 | 低-中 | 内部互引(整组搬) | 现在 |
| **5 discuss/ 归位** | 先读 `oc-discuss.py` 定性 → 归 brain-mcp 或 render/commands | 低 | 否 | 现在 |
| **6 scripts→materialize(大步,内部分)** | 6a `views/`(叶子先);6b `check/`(叶子);6c `assemble/`;**6d `resolve/`(roster_resolver)= 危险点,shim 三步** | 中-高 | **是(roster_resolver 全局 + brain-mcp)** | **等 core 收口后** |
| **7 bridge→materialize/render(合前后端)** | `bridge/cc·codex`→`render/`;`gen-profiles`→`render/hermes/`;`hands.yaml`→`render/`;改 `projector.py` 的 `ENGINES_F` + `dispatch.sh` 派发路径 + install + oc-init | 中-高 | 是(projector/apply 路径) | **等 core 收口后** |
| **8 README + 收尾** | 重写顶层 README + 写组织铁律;CI `paths:` 同步。**team-ops/eval 不改名**(保留原身份) | 低(浅) | 否 | 末 |
| **9 验收** | regen `.gen`;跑全 CI 套件 + selftest;live 冒烟(install-team + brain-mcp 重连) | — | — | 末 |

**波次 1-5 可现在做(零碰 core);波次 6-7 必须等你 core 收口**(它们重排 scripts/bridge,会与 core 整合撞)。每波一个 commit/分支,CI 不绿不进下一波。
> 注:`team-ops/` 和 `eval/` **保留原名原结构**,不参与本次重组——它们已有清晰身份(team-builder 治理工具箱 / 测工作)。team-ops 唯一变化 = pipeline 加一个 `ingest/` 站(波次 4)。

### 6.1 唯一危险点(波次 6d):`roster_resolver.py` 共享库

`resolve/roster_resolver.py` 被 **team 编译器 + brain-mcp 运行时**两边 import。别硬切,shim 三步走:

1. 真身迁 `materialize/resolve/roster_resolver.py`;旧址 `team/scripts/roster_resolver.py` 留 `from materialize.resolve.roster_resolver import *`(shim,brain-mcp 旧 import 照活)→ **CI 绿**。
2. 改 brain-mcp 的 `sys.path`/import 指向新址;跑 brain-mcp selftest 全套 → **绿**。
3. 删 shim → **绿**。

其余共享 import(`oc_paths`/`manifest`)同法。每步之间皆可工作、可回滚。

### 6.2 每波验收命令(套用现有 CI = `team-roster-validate.yml`)

```bash
python3 <materialize>/resolve/roster_resolver.py --selftest
python3 <materialize>/assemble/manifest.py --selftest
python3 <materialize>/render/projector.py --selftest
python3 <materialize>/render/plugins.py --selftest          # 原 materialize.py
python3 <team-ops>/pipeline/ingest/reverse-import.py --selftest  # 若有
python3 <materialize>/check/validate_roster.py --regen
python3 <materialize>/check/check_doc_drift.py
python3 brain-mcp/routing.py && python3 brain-mcp/selftest.py   # brain 侧不回归
bash    <materialize>/views/gen-team.sh                      # regen .gen 无漂移
```

---

## 7. 组织铁律 + 不变式

- **铁律(写进顶层 README + core/README)**:新文件先问它属于 —— 声明→`core` · 机械物化→`materialize` · team-builder 治理动作→`team-ops` · 交付物验证→`eval`。**答不出 = 不属于 team**(运行时→brain-mcp;底座→infra;外部件→reference)。
- **core 不动**:重组只动 core 周围的机器;源文件(roster/roles/resources/skills)路径稳定。
- **team-ops / eval 不改名**:它们已有清晰身份(team-builder 治理工具箱 / 测工作),保留;不为对称强行改名。
- **materialize ≠ team-ops**:前者是确定性编译器(无 agent),后者是 team-builder agent 的治理工具箱(经 MCP);不并、不强求对称。
- **三者正交,各答一个问题**(§2.1,判据):声明→手(零 LLM,机械)= materialize · 设计队伍(LLM,治理)= team-ops · 验交付(零 LLM,真值)= eval。分界测试:apply=controller→compiler(materialize 零 LLM)· score_native 测队 / qa.sh 测活 · validate_roster 只看 roster 结构。
- **共享库经 shim 迁**:任何被 brain-mcp import 的 team 文件,迁移必经"留 shim→改 importer→撤 shim"三步。
- **每波 CI 绿**:不绿不进下一波;每波可独立回滚。
- **render 开闭**:加一只手 = 在 `materialize/render/` 下加一个子目录,不动 resolve/check/assemble。
- **学习闭环不回 team**:L2(reflux deposit→记忆→Hermes 炼 skill)归 brain-mcp;team 只经 `team-ops/pipeline/ingest` 有门接收其产出。

---

## 附录 A:完整 当前→目标 文件映射(迁移清单)

> ✅=已归位不动 · →=迁移 · 删=删除 · 拆=拆到多处。**core/ 与 team-ops/ 与 eval/ 整体保留,只 team-ops 加一 ingest 站。**

### `core/` ✅ 源(不动)
`roster.yaml`(+`roster.schema.json`)· `roles/*.md`(30,含 _HUMAN)· `resources.yaml`(+`resources.schema.json`)· `skills/*.md` · `README.md`
→ 新增:命令 procedure skill(§5.3,从 bridge/commands 提升)· `roster.example.yaml`(从 schema/ 迁入)

### `scripts/`(19 文件)→ `materialize/`(+ 个别外迁)
| 现状 | 目标 |
|---|---|
| `roster_resolver.py`(曾名 roster_v2) | `materialize/resolve/`(shim 三步迁;brain-mcp 共享) |
| `oc_paths.py` | `materialize/resolve/` |
| `validate_roster.py` · `check_doc_drift.py` | `materialize/check/` |
| `manifest.py` | `materialize/assemble/` |
| `projector.py` | `materialize/render/` |
| `materialize.py`(kind×hand) | `materialize/render/plugins.py`(改名免回声) |
| `gen-profiles.py` | `materialize/render/hermes/` |
| `gen-team.sh` · `gen-portal-view.py` · `gen-roster-view.py` · `gen-handoff-roles.py` | `materialize/views/` |
| `install-team.sh` | `materialize/install/` |
| `equip.py` · `resource_pk.py` | `team-ops/recommend/` |
| `cc.sh` · `oc-cc.sh` · `cc-headless-guard.sh` | `materialize/render/cc/` |
| `project-workspace-shared.sh` | **删**(退役 shim) |

### `bridge/` → 拆(render + core + brain-mcp)
| 现状 | 目标 |
|---|---|
| `hands.yaml`(+capability-matrix)· ~~`hooks.yaml`~~(**已退役**,hook 声明→`resources.yaml` kind:hook)· `emit.py`(新) | `materialize/render/` |
| `project.sh` | `materialize/render/dispatch.sh`(改名免撞"项目") |
| `oc-init.sh` | `materialize/install/` |
| `cc/`(apply.sh, hooks/, tool-policy.yaml, selftest_*) | `materialize/render/cc/` |
| `codex/apply.sh` | `materialize/render/codex/` |
| `commands/{brain,learn,team,work}.md` | **已迁 `core/commands/`**(kind:command,flat-artifact-kinds);登记 `resources.yaml`;per-hand 投影由 capability-matrix 分流(§5.3) |
| `README.md` + external_bridge 指针 | `materialize/render/README.md`(实体在 `brain-mcp/bridge.py`) |

### `team-ops/`(21 文件)✅ 治理(保留;加 ingest 站)
`pipeline/{discover,evaluate,vet,apply}`(+ **新增 `ingest/`**)· `mcp/` · `methodology/` → `measure/` · `routing/` → `measure/routing/` · `checkup.py` → `measure/` · `recommend/`(新,收 equip+resource_pk)· `selftest_lifecycle.sh`

### `learn/` → 拆三处(解散)
`oc-reflux-reflect.py`→**brain-mcp** · `promote-learned.py`+`reverse-import.py`+`learn-skill.py`→`team-ops/pipeline/ingest/`

### `discuss/` → `oc-discuss.py` 待定性后归位(brain-mcp 或 render)

### `schema/` → 溶解
`manifest.schema.json`→`materialize/assemble/` · `roster.example.yaml`→`core/`

### `eval/` ✅ 验证(不动) · `docs/` ✅ · `reference/` ✅(submodule) · `.gen/` ✅(materialize 产物)

---

## 附录 B:brain-mcp/ 分层(边界对照,非本章重组范围)

| 层 | 文件 | 职能 |
|---|---|---|
| 装配+面闸 | `server.py` · `persona.py` · `surface.py` | 瘦装配器 + (principal,role) 面闸 |
| L2 意图 | `work_api` · `team_api` · `squad_api` · `learn_api` · `recall_api` · `cockpit_api` | 手经 MCP 调的纵切意图 |
| L3 原生适配 | `kanban_tools` · `team_tools`(读 core/roster)· `routing` · `memory_tools` · `notebook_tools` · `reflux` · `plan_tools` · `housekeeping` · `hermes_native` | 包原生 Hermes,Zone-0 无 LLM |
| 运行态+身份 | `project` · `projects_registry` · `projects_sync` | project 解析 + 每项目之家 |
| bridge+旁路 | `bridge.py`(external-bridge worker)· `lark_notify` · `housekeeping_tick` | 人驱动手插进 worker 生命周期 + 通知 |
| 测试 | `selftest*.py` | 各子系统回归 |

> **缝**:brain-mcp `team_tools` import `materialize/resolve/roster_resolver` 读 `core/roster.yaml` —— team 是源、brain 是消费者。**学习闭环(reflux)本体在 brain-mcp,不在 team。**

---

## 关联
- [`team-paradigm.md`](team-paradigm.md)(标准件/个性化 · 物化↔反向投射 · slash=糖实质=MCP+skill)· [`resource-model.md`](resource-model.md)(底座/资源/profile · §9 core vs 非core 同心圈 · 两模式 A严/B松)· [`team-meta-model.md`](team-meta-model.md)(节点/硬轴/selector/A2A)· [`command-surface.md`](command-surface.md)(/team↔/work 手侧命令面)· [`learning-lines.md`](learning-lines.md)(学习环跨三子系统)。
- ADR 0016(catalog 解散→原生件归原生层)· 0034(元模型 v2)· 0036(编译器 substrate→manifest→projector + ruler)· 0047/0048(资源模型 + 两模式)· 0021(reflux)· 0039(每项目 squad)。
- 代码锚点(现状,迁移起点):`team/scripts/*`(19 文件)· `team/bridge/{hands.yaml,project.sh,cc/,codex/,commands/}` · `team/learn/*` · `team/discuss/oc-discuss.py` · `brain-mcp/server.py`(`team_tools` import `roster_resolver`)。
