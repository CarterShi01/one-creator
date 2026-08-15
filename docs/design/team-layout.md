---
doc: design
title: "team/ 顶层目录设计 — 一源 + 确定性编译器(materialize)+ team-builder 治理工具箱(team-ops)+ 验证(现状)"
status: current
canon: team-layout
summary: "team/ 的目录结构:一源 core/ + Team 专属编译器 materialize/(api 门 → model → compile → install)+ team-builder 的治理工具箱 team-ops/ + 验证闸 eval/ + reference/；OC 客户端与 bundle 运输由顶层 distribution/ 所有"
adrs: ["0016", "0034", "0036", "0047", "0048", "0021", "0039", "0055", "0099"]
last_reconciled: "2026-08-15"
---

> 📌 **命名换算(ADR 0099,2026-08-08)**:本章旧称的统一资源注册表 `resources.yaml` 已从 team 搬出、升级为**全局能力目录** `team/core/catalog.yaml`(122 条);schema 同步为 `team/core/catalog.schema.json`。语义一字未改 —— Team 从此只留 role/profile/binding。

# team/ 顶层目录设计

> **本章 = team/ 文件级目录结构的 canonical(现状)。** 回答:① team/ 顶层为什么这么分(设计模式);② 每块现在在哪。
> 概念骨架见 [`team-paradigm.md`](team-paradigm.md) / [`resource-model.md`](resource-model.md) / [`team-meta-model.md`](team-meta-model.md);本章是它们在**目录结构**上的投影。
>
> **状态:迁移已完成(2026-07 初)。** 原"目标态设计"提的四段目录(resolve/check/assemble/render)**落地时收敛为
> `model/ + compile/` 两桶**(§4 有差异说明);施工波次/逐文件映射的原稿在 git 历史,本章只留现状与仍然成立的设计判据。

## 0. 一页结论

- **顶层 = 一源 + 三类异质关注点(不强求对称)**:`core(源)`· `materialize(确定性编译器:core→手)`· `team-ops(team-builder agent 的治理工具箱)`· `eval(交付物验证)`。
  对应标准模式:**Ports & Adapters**(core=domain,每只手=输出适配器)叠 **Compiler pipeline**(source→IR→per-hand backend);`team-ops` 不是编译器阶段,是**一个 agent(team-builder)经 MCP 调的治理工具箱**,性质不同,故不并入 materialize、不强求动词对称。
- **materialize 内部 = api 唯一公共门(ADR 0055)+ model(数据模型/校验)+ compile(渲染/派发)+ 过渡期 install/state**。产品 CLI、bundle 构建和分发服务已经归顶层 `distribution/`。
- **team-ops 保持原身份**:治理角度 / 9 步生命链路 / 经 `team-ops-mcp` 绑 `team-builder` profile(现状详见 [`team-roster.md`](team-roster.md) §team-ops 现状)。`eval` 同样保留原名原构。
- **边界**:`team/` = as-code 设计时;`brain-mcp/` = 运行时。学习闭环(reflux deposit→记忆→Hermes 炼 skill)/ squad / bridge worker **都不在 team**。
- **组织铁律**:新文件先问"它属于源生命周期哪一段(声明/物化/验证),还是 team-builder 的治理动作";答不出 = **不属于 team**(运行时→brain-mcp;底座→infra;外部件→reference)。**永远不再有名叫 `scripts` 的筐。**

---

## 1. 边界:team/ ↔ brain-mcp/(读码得出的硬事实)

`brain-mcp/server.py` 是瘦 MCP 装配器;`brain-mcp/domains/team/team_tools.py` 经 **`from materialize import api`**(ADR 0055 唯一门,`_paths.py` sys.path 接线)读 `team/core/roster.yaml`。这条跨子系统依赖揭示了真正的边界:

| | **team/** | **brain-mcp/** |
|---|---|---|
| 是什么 | as-code 编写态:声明团队 + 物化成手 + 演化 | 运行时控制面:手经 MCP 调的意图(work/team/learn/squad)+ 运行态 |
| 生命周期 | git / 设计时 | 进程 / 运行时 |
| 谁拥有 source | ✅ `core/` 唯一真相源 | ❌ 只**读** roster(经 `materialize.api`,不深捅内部) |
| 学习闭环(reflux deposit→记忆→Hermes 炼 skill) | ❌ | ✅ `brain-mcp/domains/memory/reflux.py` / `brain-mcp/app/learn_api.py` |
| 运行态(squad / projects 注册) | ❌ | ✅ `brain-mcp/app/squad_api.py` / `brain-mcp/domains/project/projects_registry.py` <br>(bridge worker 已删,ADR 0111 之后;外部手改拉模型) |

> **关键依赖已收口**:曾经"两边直 import `roster_resolver`"的危险共享,已由 **api 门**(`materialize/api.py`)取代——brain-mcp 只碰门,不碰门后目录;materialize 内部随便重排不惊动消费者(ADR 0055,这次迁移本身就是证明)。
> **`core/` 路径稳定**:brain-mcp 读 `core/roster.yaml`,重组全程 core/ 未动。

---

## 2. 设计模式:一源 + 确定性编译器 + agent 治理工具箱(异质,不强求对称)

team/ 本质 = 一份**平台无关的声明源**(core),被一个**确定性编译器**(materialize)投到多手,被一个 **agent 的治理工具箱**(team-ops)演化,被一道**验证闸**(eval)把关。这四块**性质不同**,不强求成一组对称动词:

```
                     ┌─────────── team-ops(team-builder agent 的治理工具箱,经 MCP)──────────┐
                     │  9 步生命链路:咨询→搜外部→评估→vet→[ingest 摄取]→装→整评→替换/合并/下线  │
                     ▼                                                                      │
   ┌────────┐   materialize(确定性编译器,无 agent)                                          │
   │  core  │ ──── api 门:model(解析+校验+IR)→ compile(渲染)→ install ──▶  运行的手 ────────┘
   │ (源)   │                                                          │
   └────────┘ ◀──────────────── eval(交付物独立核验)◀──────────────────┘
```

- **core = domain / source of truth**:纯声明,不依赖任何手。
- **materialize = 确定性编译器**(Ports & Adapters 的输出适配器 + Compiler 的 frontend→IR→backend)。机器/CI 跑,无 agent。
- **team-ops = team-builder agent 的治理工具箱**:9 步生命链路 + 治理闭环,经 `team-ops-mcp` 暴露成 typed 工具给 `team-builder` profile 调。**性质 = 给一个 agent 用的工具**,不是编译器阶段 → 不并入 materialize、保留原身份。其中 **ingest 站** = 把学习候选/手商店能力**有门**摄取回 core(Mode B→A 上匝道)。
- **eval = 验证闸**:交付物独立真值核验(测工作,与 team-ops 的"测团队"正交)。

### 2.1 三者正交:各答一个不同问题(读码定性 2026-07-01)

`materialize` / `team-ops` / `eval` 不是同一件事的三段,是**三条正交轴**——**对象不同、时机不同、要不要 LLM 不同**。判一个文件属谁,就问它在答哪个问题:

| 层 | 唯一提问 | 对象 | 时机 | LLM? |
|---|---|---|---|---|
| **materialize** | 「把 core 声明**翻译并装配**成手,对不对?」 | 声明 → 手 | 改 roster/resources 时(CI/机器) | **零** |
| **team-ops** | 「这支**队伍设计**得对不对、该加/改/并谁?」 | 团队本身 | 人 / team-builder 驱动 | **重度**(routing/equip) |
| **eval** | 「这次**任务执行**得对不对?」 | 一次交付 | 任务跑完后 | **零**(客观真值源) |

三条两两的**分界测试**(读码得出,可当 reviewer 判据):

- **materialize ↔ team-ops** —— 看**谁 orchestrate 谁**。team-ops 的 `pipeline/apply/apply.sh` *调用* `materialize/compile/hermes/gen-profiles.py` + `materialize/install/install-team.sh`,这是 **controller→compiler**:治理层编排编译层,编译逻辑本体全在 materialize。**materialize 里没有一个 LLM 调用**;team-ops 里也没有任何物化逻辑(只经 api/subprocess 调 materialize)。
- **team-ops ↔ eval** —— 看**对象是队还是活**(「测团队 vs 测工作」)。`team-ops/routing/score_native.py` 用 LLM 探针测路由准确率+混淆矩阵 = roster **设计质量**;`eval/validators/*` 用退出码/gh CI/gitleaks/fixture 测**某只手这次干得对不对**,零 LLM。
- **model 的校验 ↔ 两者** —— `model/validate_roster.py` = **静态 as-code 不变式**(schema/悬空引用/环/provenance FK/文档 owner↔bind),阻塞式 CI 门,只看**结构**;与 eval(运行时交付)、team-ops(内容质量启发,非阻塞)不同轴。

> **一句话**:分界不靠目录名对齐,靠"答哪个问题"。**声明→手(零 LLM,机械)= materialize · 设计队伍(LLM,治理)= team-ops · 验交付(零 LLM,真值)= eval**。

### 2.2 入向学习:`reference/` 的四面(反投影三正交轴,ADR 0052 · 定性 2026-07-01)

§2.1 三条轴是**出向**(把 core 造成手、评交付)。`reference/`(只挖不跑的外部 OSS)是**入向**——从社区学东西回 team。关键洞察:**入向学习 = 把每个源按『产出落到哪个平面』分流**,而"哪些平面"正是三正交轴的**入向投影 + core**。落成**四面**(`sources.yaml` 的 `mined_for`,一源可多面):

| 面 | 挖什么 | 落哪(平面) | 闭合方式 | webui 能完成? |
|---|---|---|---|---|
| **resource** | 资源公民(role/skill/mcp/cc-plugin) | **core** | 自助闭环:team-ops evaluate/vet → HITL ingest → materialize install | ✅ 能(数据面) |
| **team-ops-method** | 团队构建方法论(9 步链路/评估) | team-ops(改代码) | 只提案:出 ADR → 人审 → CC 改 `team-ops/` | ❌ 提案 |
| **materialize-method** | 更统一/抽象的物化编译 | materialize(改代码) | 只提案:出 ADR → 人审 → CC 改 `materialize/` | ❌ 提案 |
| **eval-method** | 更好的交付真值预言机/validator | eval(改代码) | 只提案:出 ADR → 人审 → CC 改 `eval/validators/` | ❌ 提案 |

**闭环 vs 开环的第一性根因 = 学习产物是「数据」还是「代码」**:`resource` 产出**数据**(as-code 公民),现有管道天生吃它 → 自助闭环,创始人只在 webui 点头;三个 `-method` 产出**机制** → 只能出 ADR 建议,交 CC 实现。命名不对称是刻意的(1 名词=数据面自助,3 个 `-method`=机制面提案)。

**派生不变式(`validate_roster` 规则 4f,CI 强制)**:`face=resource ⇒ 可带 kinds`;`face=*-method ⇒ 不得带 kinds`。**每源一个 miner skill**(`team/core/skills/learn-from-<id>.md`,骨架 `team/reference/reference-miner-template.md`),产出带 `provenance.derived_from=<id>`(4e FK 校验;0061 起 FK 双靶,records 面注册表也算)。

> 同款 miner 机制已推广到 records 承载(`context/reference/`,ADR 0061 ⑥ / 0080)——reference 跟着消费者住。

---

## 3. 顶层目录(现状)

```
team/                    # team-as-code · 一源 + 确定性编译器 + agent 治理工具箱 + 验证
├── core/                # 源   唯一手写真相源:roster/roles/resources/skills/commands/hands.yaml/labels.yaml(+schema)
├── materialize/         # 物化 core → 运行的手(确定性编译;api.py = 唯一公共门,ADR 0055)
│   ├── api.py           #   门:消费者(brain-mcp/team-ops/CI)只碰这里
│   ├── model/           #   数据模型+校验:roster_resolver · manifest(+schema)· validate_roster · check_doc_drift · check_api_boundary
│   ├── compile/         #   渲染+派发:projector · emit · plugins(kind×hand)· dispatch.sh · cc/ codex/ hermes/ views/ _shared/
│   ├── install/         #   部署:install-team.sh · oc-init.sh
│   ├── serve/           #   兼容 shim；canonical 实现在 distribution/bundle/
│   ├── state/           #   运行态路径/账本:oc_paths · oc_usage
│   ├── client/          #   兼容 shim；canonical OC 客户端在 distribution/cli/
│   └── tests/           #   兼容 shim；分发回归在 distribution/tests/
├── team-ops/            # 治理 team-builder 的 9 步生命链路(pipeline/{discover,evaluate,vet,apply} · mcp/ · methodology/ · routing/ · recommend/)
├── eval/                # 验证 交付物独立真值核验(validators/)
├── reference/           # 外部 OSS(submodule,只挖不跑;sources.yaml + per-source miner)
├── docs/                # 操作面文档(架构真相在 repo docs/design/)
└── .gen/                # materialize 的输出产物(勿手编)
```

> ⚠️ **`.gen/` 的落点由 `OC_TEAM_GEN_DIR` 覆盖**(`compile/hermes/gen-profiles.py`:
> `GEN_ROOT = os.environ.get("OC_TEAM_GEN_DIR") or <team>/.gen`)。把它设成**相对路径**、
> 又恰好在 `team/.gen/` 里跑,就会套出 `team/.gen/.gen/…` 这样的嵌套产物;
> 而 `.gitignore` 只挡了 `/team/.gen/profiles/` 这**一层**,嵌套副本挡不住、会被提交进仓。
> 工作树里今天确实存在这么一份误落(`team/.gen/.gen/.gen/`,2026-08-05 随 `d6d73bc9` 混入)。
> **改这个变量时用绝对路径**,并顺手确认 `git status` 里没有多出 `.gen/.gen/`。

顶层读起来:**core 在中心,materialize(机械编译器)往外投到手,team-ops(team-builder 的治理工具箱)演化它,eval 把关。**

> ✅ **遗留空壳已清干净**(2026-08-08 实测):`materialize/{resolve,assemble,views,render}/` 与
> `team/{scripts,discuss,bridge}/` 全部不存在。读到旧文档里的这些路径,一律按 §4 的映射表换算。

### 3.1 顶层 `runner/` 已抽离；`distribution/` 只运输

历史 `team/materialize/client/runner/` 曾存放`oc run`实现，因为Runner最初作为随CC/Codex bundle
铺到手侧的轻量附件，直接复用了旧 materialize 分发链。该实现现已迁到顶层 `runner/`，
客户端和 bundle 运输也已迁到顶层 `distribution/`。

Runner现已包含Supervisor、Worker Pool、lease续期、durable resume、worktree与多ACP Driver：

```text
runner/                                      # 顶层Runner实现authority
distribution/cli/oc                         # `oc run`薄入口，canonical
team/materialize/compile/_shared/
  runner_bootstrap.py                        # 打包/安装适配器，保留
~/.oc/runner/oc_runner.py                    # 手侧兼容launcher，保留
```

源码抽离未改变产品契约：`oc run`命令、bundle分发、`runner.yaml`、systemd/Windows服务与默认关闭均保持；
用户仍可在拥有本机CC/Codex登录态、项目workdir与程序化ACP端点的机器上启用对应Driver。
完整机制见[`automation-runner.md`](automation-runner.md) §1.3。

所以本章铁律补一条：**distribution 可以运输一等运行时制品，但运输关系不产生源码所有权。**

---

## 4. materialize/ 内部:落地方案 vs 原设计(差异说明)

原设计提议五段动词目录(`resolve→check→assemble→render→install`);**落地收敛为两桶 + 门**:

| 原设计(未采纳) | 落地(现状) | 收敛理由 |
|---|---|---|
| `resolve/`(解析)+ `check/`(校验)+ `assemble/`(IR) | **`model/`** | 三段共享同一批数据结构与互相 import,拆三目录=人为切一个内聚模块;"模型+不变式"一桶更实 |
| `render/`(渲染) | **`compile/`** | 渲染+派发+per-hand adapter+views 一桶;`compile` 与顶层 `materialize` 不回声、不撞"项目" |
| (未预见) | **`api.py` 门 + `serve/` + `state/` + `client/`** | ADR 0055 引擎库化:唯一公共门 + bundle 分发 + 状态账本 + oc 前门 |
| `views/` 独立旁路 | `compile/views/` | 视图也是渲染产物 |

**设计判据仍然成立的部分**:阶段语义(解析→校验→组装 IR→渲染→部署)没变,只是目录颗粒变粗;
`plugins.py`(kind×hand 物化器,原名 materialize.py 改名免回声)、`dispatch.sh`(原 project.sh 改名免撞"项目")两个命名取舍按原设计落地。

**读起来一句话**:`api(门)→ model(解析+校验+IR)→ compile(渲染各手)→ install(部署)`;serve/state/client 是分发与运行态的外围件。

---

## 5. 归位结果(现状;原"解散/迁出清单"已执行完,科目账在 git)

- **learn/ 已解散(三层各归其主)**:`/learn` 命令本体→`core/commands/learn.md`(kind:command,[`flat-artifact-kinds.md`](flat-artifact-kinds.md));学习闭环 `oc-reflux-reflect.py` 等→`brain-mcp/offline/sourcing/`;反向摄取 `promote-learned.py`/`learn-skill.py`→同上(brain 侧 sourcing;环见 [`learning-lines.md`](learning-lines.md))。
- **4 个控制面命令(/brain /do /next /learn)= 一等 `kind:command`**:本体 `core/commands/<name>.md`,登记 `team/core/catalog.yaml`,per-hand 投影由 `core/hands.yaml` capability-matrix(`projection.emit`)分流;hook 同升 `kind:hook`(声明入 `team/core/catalog.yaml`,impl 在 `compile/cc/hooks/`,旧 hooks.yaml 已退役)。详见 [`flat-artifact-kinds.md`](flat-artifact-kinds.md) 与 [`command-surface.md`](command-surface.md)。
- **`schema/` 已溶解**:schema 跟着它描述的件走(`core/*.schema.json`、`model/manifest.schema.json`)。
- **`discuss/` 源码已退役**;`equip.py`/`resource_pk.py` 归 `team-ops/recommend/`。

## 6. 组织铁律 + 不变式

- **铁律(写进顶层 README + core/README)**:新文件先问它属于 —— 声明→`core` · 机械物化→`materialize` · team-builder 治理动作→`team-ops` · 交付物验证→`eval`。**答不出 = 不属于 team**(运行时→brain-mcp;底座→infra;外部件→reference)。
- **api 是唯一公共门**(ADR 0055):brain-mcp/team-ops/CI 消费 materialize 只经 `api.py`;`model/check_api_boundary.py` 机检越门。
- **core 稳定**:源文件(roster/roles/resources/skills/commands/hands/labels)路径稳定,消费者只认 core/。
- **team-ops / eval 不改名**:已有清晰身份,不为对称强行改名;三者正交判据见 §2.1。
- **compile 开闭**:加一只手 = `compile/` 下加一个子目录(adapter),不动 model/。
- **学习闭环不回 team**:L2(reflux)归 brain-mcp;team 只经有门 promote 接收其产出。
- **每波 CI 绿**(迁移期纪律,留作以后大重排的通则):不绿不进下一波;共享依赖经门/shim 迁,每步可回滚。

---

## 附录:brain-mcp/ 分层(边界对照;真相源 = `brain-mcp/README.md`)

| 层 | 位置 | 职能 |
|---|---|---|
| 装配+面闸 | `server.py` · `gate/{persona,surface}.py` | 瘦装配器 + (principal,role) 面闸 |
| L2 意图 | `intent/{control,serve,cockpit}/`(work_api · team_read+dispatch · learn_api · recall · squad_api · cockpit_api) | 手经 MCP 调的纵切意图 |
| L3 原生适配 | `brain-mcp/domains/{execution,team,memory,notebook}/` · `domains/execution/hermes_native.py` | 包原生 Hermes,Zone-0 无 LLM |
| 运行态+身份 | `registry/{project,projects_registry,projects_sync,reachability,records_sweep}.py` | project 解析 + 每项目之家 + 可达性(ADR 0061 ⑨) |
| 旁路 | `offline/{sourcing/,housekeeping/}` | 学习回流 + 通知(`dispatch/bridge.py` 已删 —— 人驱动手不再插进 Hermes worker 生命周期,改为拉租约) |
| 测试 | `tests/selftest_*.py` | 各子系统回归(run-selftests.sh 门) |

> **缝**:brain-mcp `domains/team/team_tools.py` 经 `materialize.api` 读 `core/roster.yaml` —— team 是源、brain 是消费者。**学习闭环(reflux)本体在 brain-mcp,不在 team。**

---

## 关联
- [`team-paradigm.md`](team-paradigm.md)(标准件/个性化 · 物化↔反向投射)· [`resource-model.md`](resource-model.md)(底座/资源/profile · §9 core vs 非core 同心圈)· [`team-meta-model.md`](team-meta-model.md)(节点/硬轴/selector/A2A)· [`team-roster.md`](team-roster.md)(§team-ops 现状)· [`flat-artifact-kinds.md`](flat-artifact-kinds.md)(command/hook 一等 kind)· [`learning-lines.md`](learning-lines.md)(学习环跨三子系统)。
- ADR 0016(catalog 解散)· 0034(元模型 v2)· 0036(编译器三段式)· 0047/0048(资源模型)· 0021(reflux)· 0039(每项目 squad)· 0055(api 门/引擎库化)。
- 代码锚点(现状):`team/materialize/{api.py,model/,compile/,install/,serve/,state/,client/}` · `team/core/{roster.yaml,team/core/catalog.yaml,hands.yaml,labels.yaml,commands/,skills/,roles/}` · `brain-mcp/domains/team/team_tools.py`(经 api 门)。
