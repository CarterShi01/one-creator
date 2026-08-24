---
doc: plan
title: "architecture/ 一级目录退役：终态规格与一次性切换计划"
status: approved
owner: architect
summary: "删除已被 DomainSurface、Agent Profile、Brain SurfaceRegistry、Distribution 与设计 Canon 取代的 architecture 一级 Domain；不再维护第二套系统图、system-architect 或 architecture_* 工具，并按唯一 authority 重新收敛文档、角色、投影和验证面。"
design_refs: ["top-level-module-architecture", "system-model", "declaration-modules", "citizen-object-model", "domain-resource-protocol", "agent-interface-compilation", "verification-plane"]
last_reconciled: "2026-08-16"
---

# `architecture/` 一级目录退役：终态规格与一次性切换计划

> **状态：终态已裁定，可以直接实施。** 本文件是交给执行 agent 的实施契约，不是继续讨论
> `architecture/` 是否保留的提案。除非 master 在实施前出现与本文直接冲突的新决策，执行者不需要重新做
> 架构选择。
>
> **本轮只做源码与发布物切换，不部署远端服务。** 合并、部署、安装到真实 Hand 是后续发布动作；
> 但本 PR 必须把源码、生成物、离线契约和文档一次收干净，不能留下长期兼容层。

---

## 0. 最终裁定

**退役并删除顶层 `architecture/`，不迁到别的一级目录，也不建设替代性的中央系统图。**

终态同时删除：

- `domain://architecture` 与 `ArchitectureManager`；
- `architecture_map`、`architecture_locate`、`architecture_impact` 三个 MCP 工具；
- `system-architect` System Profile、policy 与 `system-architecture` skill；
- 六轴 YAML、开放词汇表、图 schema、系统图编译器、生成图及专属 drift/contract gate；
- 所有把 Architecture 当作当前 Domain owner、运行时查询面或发布输入的声明。

终态明确保留：

- `architect` Business Role：负责一次具体系统设计、接口契约、技术路线和架构评审；
- `oc-revolution` Business Role：负责 OC 自身演进、原则判断与 ADR 级建议；
- `architecture-review-rubric` 等通用架构技能；这里退役的是模块，不是“架构设计”这项工作；
- `infra_query`：它读取 Infra 自己的 authority，必须从当前混合包装器中拆出，不能随
  `architecture_*` 一起误删；
- [`docs/design/system-model.md`](../design/system-model.md) 中的六根功能轴，但只作为解释职责的
  **文档视角**，不再是运行时协议、Domain identity 或独立 YAML 真相；
- 各 authority 自己产生的确定性、只读、可重建投影。

一句话原则是：

> **一个事实只有一个可编辑 authority；可以有多个由它确定性生成的只读投影，但不能再有一份需要人手
> 维护、还能对外回答问题的“全局副本”。**

---

## 1. 背景：它原来为什么会出现

ADR 0102 建立 `architecture/` 时，原始问题是真实的：六根功能轴、模块边界、概念归属和 canon 关系主要
存在于散文里，`/brain` 面对下列问题没有稳定第一落点：

1. 系统由什么组成；
2. 某个概念归哪根轴、谁管理、canon 在哪；
3. 修改某个对象会影响什么。

当时的方案刻意做成只读图：`axes.yaml` 只手写轴和归属，编译器再 join Domain 声明、语义卡与设计章
frontmatter，最后通过三个只读工具查询。`system-architect` 被单列出来管理这张系统图，以避免某次具体
设计和长期系统模型混在一起。

这个设计在当时不是错误。它解决的是“系统没有可查询目录”的阶段性问题，并且已经意识到中央模型最
容易变成母域，所以加了 source ref、只读和出生控制。

问题在于，最近的顶层升级改变了前提：

- concrete Domain 已用 `Manager + DomainDefinition + DomainSurface` 发布自己的事实、操作、Resource 与
  operator；
- Brain SurfaceRegistry 已成为 MCP wire 的运行时装配真相，并生成 McpClientManifest；
- Agent Profile 已从 DomainSurface operator 与 Team 公共 API 分别生成 System/Business Profile；
- Distribution 只消费 AgentProfileRelease 与 McpClientManifest，不再从 Team 或 Domain 源码猜安装内容；
- 顶层所有权和依赖方向已经由
  [`top-level-module-architecture.md`](../design/top-level-module-architecture.md) 明确裁定；
- 当前依赖方向已有静态 gate，概念与 canon 也分别有语义包和 design frontmatter/index。

因此，`architecture/` 原来负责填补的空洞已经被更靠近事实、约束更强的机制填满。它没有随升级获得新的
独占 authority，反而变成这些 authority 之上的第二套分类与拼接。

---

## 2. 当前实现与真实承重

### 2.1 当前形状

顶层目录目前包含 10 个被 Git 跟踪的文件：

```text
architecture/
├── README.md
├── api.py
├── manager.py
├── model.py
├── core/
│   ├── axes.yaml
│   ├── vocabulary.yaml
│   └── model.schema.json
├── materialize/compile/model.py
├── architecture-ops/validate_model.py
└── .gen/system-model.v1.json
```

截至 2026-08-16 的 master 基线：

| 指标 | 实测 |
|---|---:|
| 跟踪行数 | 3,213 |
| 其中生成图 | 1,775 |
| 源码、声明与说明 | 1,438 |
| 图节点 | 106 |
| 图边 | 111 |
| canon 节点 | 45 |
| 没有任何图连接的 canon | 33（73%） |
| concept + surface 节点 | 25 |
| 没有 canon 关系的 concept/surface | 9（36%） |

它的外部传播面比目录本身更大：DomainSurface catalog、AgentProfileRelease、Brain server、persona surface、
MCP manifest、semantic inventory、Cockpit 生成契约、Distribution release、测试 fixture、CI gate 和多篇
current design 都携带了它的身份或工具名。

### 2.2 它真正承重什么

`architecture/` 当前真正承担的是三件事：

| 承重 | 实现 | 性质 |
|---|---|---|
| 六轴分类 | `core/axes.yaml` | 人手维护的系统分类判断 |
| 多源 join | DomainSurface + semantic cards + design frontmatter | 可重建索引 |
| 三个查询 | map / locate / impact | 对生成图的只读查询 |

它不拥有业务对象、运行状态、写路径、事务、不变量或用户数据；`mutations` 为空。没有任何核心业务模块
需要它才能读写自身 authority。生产请求路径上唯一的代码消费是 Brain 对三个查询工具的包装和注册。

所以它是**高传播、低业务承重**：删错会造成发布契约与测试大面积漂移，但不会迁移任何业务数据，也
不会改变 Goal、Project、WorkItem、Team、Infra、Storage、Runner 的事实或状态机。

### 2.3 使用证据

对当前仓库已入库的 `e2e/report/**/*.jsonl` 解析真实 `tool_use` 事件后，三个 Architecture 工具的调用数
均为 0。报告里的 117 次字符串出现全部来自 session 初始化时下发的工具清单，不是调用。

这不是生产遥测，也不能证明未来永远没人问系统问题；它证明的是：现有验证和主流程并不依赖这三个工具，
而系统为它们长期支付了常驻 schema、发布扩散和维护成本。

### 2.4 查询质量不足以承担“影响分析”

`architecture_impact` 只沿手工/稀疏边走一跳，并不是代码或发布依赖分析：

- Agent Profile、Distribution、WorkItem 等升级后的关键模块没有完整依赖边；
- Runner 被映射到 WorkItem execution canon，而不是准确表达 Supervisor、Driver、Card/lease authority
  之间的依赖；
- 部分 locate/impact 在多篇候选 canon 中按排序取第一篇，返回“一个答案”不等于做出了正确裁定；
- 对 WorkItem 一类高连接概念，结果会扩成同轴大清单，却仍没有真实代码依赖。

因此保留 `impact` 会制造比“没有自动答案”更危险的状态：它给出结构化、看似确定、实际上不完整的
答案。真实影响面应由 current canon、代码检索、静态依赖 gate 和专项测试共同得出。

---

## 3. 为什么不能只“收窄”

可以想象三种中间方案，但都不采用。

### 3.1 只保留 `axes.yaml`

不采用。六轴已经在 `system-model.md` 中完整解释；再留 YAML 就仍有两份可编辑事实，并继续要求模块、
Domain 数量与 canon 归属同步维护。YAML 没有独立运行消费者时，机读形态本身不是价值。

### 3.2 只保留生成图和 `locate`

不采用。为了一个低频查询保留图 schema、词汇、compiler、runtime wrapper、tool schema、profile 和多级
发布物，仍然是用一个中央副本换取便利。当前图的覆盖率与歧义处理也达不到可信目录的标准。

### 3.3 新建 `SystemCatalogRelease` 或换个目录重做

不采用。这会把问题从 `architecture/` 搬到另一个名字下，并增加第三份 release。当前没有经过验证的
消费者、SLO 或查询集可以证明它值得存在。

未来只有在出现**有证据的产品需求**时，才允许另开设计：例如真实使用记录显示跨 authority 定位是高频
瓶颈。即便那时，也只能做一个位于 application/tool 层的薄查询器：请求时读取各模块已经发布的制品，
返回稳定 ref、provenance 和全部歧义；不得手写模块事实，不得恢复 `impact` 的伪依赖图，不得重新成为
Domain。

---

## 4. 终态架构：每类问题只去一个地方

```text
各 concrete Domain 的 Model / Manager / Provider
        │
        ├──→ DomainSurfaceCatalog ──→ Brain SurfaceRegistry ──→ McpClientManifest
        │                          └─→ Agent Profile System projector
        │
Team Role / Skill / Resource ─────────→ Agent Profile Business projector
                                           │
                                           ▼
                                    AgentProfileRelease

McpClientManifest + AgentProfileRelease ──→ Distribution ──→ 各 Hand 安装物

设计判断 ──→ docs/design frontmatter + current canon
历史决策 ──→ docs/adr
概念语义 ──→ semantic cards/package
代码依赖 ──→ import 边界 + static dependency gate
```

### 4.1 唯一 authority 映射

| 问题 | 唯一可编辑 authority | 允许的只读投影/消费者 |
|---|---|---|
| 哪些 Domain 参与发布 | `domain/surface_compile/discover.py` 的显式发现注册 | `.gen/domain-surfaces.v2.json` |
| 某 Domain 有什么对象、操作、Resource、operator | 该 Domain 的 `model.py`、`manager.py` 或轻量 `domain.yaml` | DomainSurfaceCatalog |
| Brain 实际暴露什么 wire | Brain SurfaceRegistry/注册代码 | `.gen/mcp-client-manifest.v1.json`、wire fixture |
| Agent 是谁、需要什么 | Domain operator 或 Team Role/Skill/Resource | AgentProfileRelease |
| 各 Hand 安装什么 | Distribution target policy + 两份输入 release | package、installation plan、ledger |
| 顶层模块由谁拥有、依赖往哪 | `docs/design/top-level-module-architecture.md` | design index、Agent 按需阅读 |
| 系统职责如何理解 | `docs/design/system-model.md` | 人与 Agent 按需阅读 |
| 当前设计 canon 是哪些 | 各 design 文档 frontmatter | `docs/design/README.md` 自动索引 |
| 一个概念是什么意思 | semantic card | semantic package/handbook |
| 改代码会触碰哪些模块 | 实际 import/调用与 dependency policy | 静态 dependency gate、测试、代码检索 |
| 基础设施对象与影响 | Infra 自己的 Model/Manager | `infra_query` |

这里的“唯一”指唯一可编辑 authority。`.gen`、release、index、fixture 可以存在，因为它们由 authority
确定性产生、可删除重建、受 drift gate 约束；它们不能被手改，也不能反向成为输入。

### 4.2 角色收敛

终态只保留两条现有职责线，不为 Architecture 留第三顶帽子：

| 场景 | 角色 | 产物 |
|---|---|---|
| 一次具体技术设计、接口与评审 | `architect` | design、contract、review |
| OC 全局演进、原则、ADR 级重对齐 | `oc-revolution` | 演进建议、ADR 草案 |

`system-architect` 的产物只有 Architecture 图本身；目录退役后角色失去独占对象，因此必须一并删除。
不要把它改名后保留，也不要把 `system-architecture` 图维护说明塞给 `architect` 或 `oc-revolution`。

`/brain` 遇到“OC 的模块归属、边界、为什么这样设计、升级会影响什么”时，应显式以
`profile="oc-revolution"` 启动后台 run，并给出当前 repo workspace，让它读取 current design、ADR 与
代码；普通业务状态与动作仍走默认 `oc-cockpit`。Cockpit 的常驻 `oc-cockpit` profile 收窄为业务态
查询、诊断和经确认写回，不再承诺靠三张 Architecture 工具回答系统设计问题。

---

## 5. 一次性切换范围

本轮采用一个实现分支、一个 PR、一次删除，不提供 deprecated alias，不保留空 `architecture/README.md`，
也不返回“工具已退役”的兼容工具。

### 5.1 必须删除

1. 整个被跟踪的 `architecture/`；
2. `brain-mcp/app/architecture_api.py` 中的 Architecture 部分；该文件应改造成独立
   `brain-mcp/app/infra_api.py`，只注册 `InfraManager`；
3. `brain-mcp/_repo.py` 的 `architecture_api()`；
4. `agent-profile/system/policies/system-architect.md`；
5. `agent-profile/system/skills/system-architecture.md`；
6. `agent-profile/system/system_projector.py` 中 `system-architect` binding；
7. Architecture 专属 gate 与 CI path；
8. `team/.gen/TEAM.md`：它声称由一个仓内已不存在的 `gen-team.sh` 生成，且在 System Profile 已移出 Team
   后仍幽灵般列着 `system-architect`。不要手改这一行；删除这份不可重建的旧投影，并把仍指向它的 live
   文档改指 Team API/roster 或可重建的 `team/.gen/roster.v1.json`。

### 5.2 必须改造但不能误删

| 位置 | 动作 |
|---|---|
| `brain-mcp/app/architecture_api.py` | `git mv` 为 `infra_api.py`，删 Architecture 文案/加载/注册，只留 Infra 反射包装 |
| `brain-mcp/server.py` | import/register `infra_api`；删除 Architecture 注册条件与注释 |
| `brain-mcp/kernel/boundary/persona.py` | 删除三个工具；把混合的 `ARCHITECTURE` 集合收敛/改名为只含 `infra_query` 的 `INFRA_QUERY`（或同义清晰名称） |
| `team/core/roster.yaml` | 从 `oc-cockpit` allowlist 删除三个工具，并把“OC 全景”改为准确的“OC 业务态”；保留 `infra_query` |
| `distribution/entrypoints/specs/brain.md` | 系统架构类问题指定 `profile="oc-revolution"`；普通问题仍走默认 backend；本地 guide 仍可解释基础心智 |
| `domain/surface_compile/discover.py` | 从 `DOMAIN_DIRS` 与 `MANAGERS` 删除 Architecture；其余 9 个 Domain 不动 |
| `domain/store.py` | 删除仅为 Architecture YAML 特形保留的注释/示例；不要改变通用 store 行为 |
| `.github/workflows/domain-validate.yml` | 删除 `architecture/**` path filter；保留会触发 Domain/Profile/Brain gate 的其他真实输入 |
| `tools/verification/agent_interface_gate.py` | 删除两条 Architecture step；其余 gate 顺序不变 |

### 5.3 运行时和测试传播面

必须同步清理：

- Brain server import/registration 和 `_repo` loader；
- `selftest_architecture.py` 整个测试文件；
- `selftest_layering.py`、`selftest_persona.py` 中工具集合、数量、注册次数和说明文字；
- MCP wire baseline；
- semantic inventory；
- Cockpit `brain-surface.gen.ts`；
- DomainSurface、McpClientManifest、AgentProfileRelease 和 Distribution releases；
- README 中 Architecture 独立验证命令。

不要手改生成 JSON、content-addressed blob、tarball 或 `.gen.ts` 成员；只改源，再按 §7 顺序重生成。

### 5.4 文档与 ADR

必须新建一篇 accepted ADR（实施时先同步 master，使用当时下一个可用编号；当前基线预计为 0118），建议
标题：

> `architecture/ 退役：系统事实回归各 authority，设计 canon 负责解释，不建中央图`

新 ADR 应 `supersedes: "0102"`，至少回指本 plan 的 `design_refs`。同时把 ADR 0102 改为：

```yaml
status: superseded
superseded_by: "<新 ADR id>"
superseded_note: "Agent 接口编译升级后，DomainSurface、SurfaceRegistry、Agent Profile、Distribution 与 current design 已分别接管其有效职责；中央系统图、三查询与 system-architect 退役。"
```

ADR 0102 正文作为历史保留，不改写成“当初从未成立”。ADR 0103、0104、0113 中提到 Architecture 的内容
也是当时上下文，原则上不重写；由新 ADR 明确覆盖冲突结论。

下列 current design 必须同步到终态并刷新 `last_reconciled`：

| 文档 | 必须改成什么 |
|---|---|
| `top-level-module-architecture.md` | Domain owner 从 10 改 9；删除 Architecture 行与 L0 图节点；明确系统级设计由 current canon 表达 |
| `system-model.md` | §2.1 改为 9 个 owner；删除“系统模型可查询”章节；六轴只保留为文档职责视角 |
| `declaration-modules.md` | Typed Manager Domain 从 7 改 6；删除 Architecture 分组和 ADR 0102 的 current 回指 |
| `system-directory-functional-view.md` | 源码树删除 `architecture/`；更新 Domain 分组 |
| `agent-interface-compilation.md` | 删除 Architecture 作为 catalog 公共输入的表述，改为 DomainSurfaceCatalog/validator |
| `code-comment-convention.md` | 删除拿 `architecture_map` 当现行工具的说明 |
| `domain-resource-protocol.md`、`citizen-object-model.md` | 若存在 owner/profile 数量或 Architecture current 描述，一并改为 9/6 与新 authority |
| `README.md` | 删除 Architecture validation 命令与一级目录说明 |

`docs/briefs/` 与 `docs/handoff/` 中已经完成的历史计划/报告可以保留原文，不要为了零字符串重写历史；
但仍被标成 approved/current、会指导下一次执行的 brief 必须加“该 Architecture 步骤已被新 ADR 取代”或
改成现行命令。特别检查 `agent-interface-compilation-implementation-plan.md` 中的 B02 和 gate 清单。

---

## 6. 实施顺序（同一 PR 内）

### W0：建立干净基线与决策锚

1. 从最新 `origin/master` 建全新 clean worktree/branch，不在带未跟踪 E2E 报告的工作树开工；
2. 记录基线 SHA 和下列 gate 结果；
3. 创建 superseding ADR，更新 ADR 0102 生命周期；
4. 在任何删除前确认 `infra_query` 的 wire/selftest 基线，防止混合包装器拆分时误伤。

基线命令：

```bash
git fetch origin master
git rev-parse origin/master
python3 domain/ops/compile-surfaces.py --check
python3 agent-profile/ops/compile.py --check
python3 brain-mcp/ops/compile-client-manifest.py --check
python3 brain-mcp/app/semantic/compiler/build.py --check
python3 brain-mcp/app/semantic/compiler/inventory.py --check
python3 tools/gen-cockpit-artifacts.py --check
python3 tools/verification/check_agent_interface_dependencies.py
```

任一基线红且与 Architecture 无关时，记录为 pre-existing failure；不要通过顺手修改不相关业务来掩盖。

### W1：先拆出 Infra 的独立注册口

1. `git mv brain-mcp/app/architecture_api.py brain-mcp/app/infra_api.py`；
2. 文件只加载 `_repo.infra_manager()` 并反射注册 `InfraManager`；
3. server 改为独立 import/register；
4. persona 集合只保留 `infra_query`，名称不再叫 Architecture；
5. 先跑 Brain 的 architecture/layering/persona 专项测试，确认 `infra_query` 仍存在且仅注册一次。

这是唯一需要先于删除完成的解耦。不得把 `infra_query` 复制进新的中央目录。

### W2：删除 Domain、Profile 和工具

1. 从 Domain discovery 删除 Architecture；
2. 删除 `system-architect` policy/skill/binding；
3. 删除三个工具在 persona、oc-cockpit allowlist、测试期待中的成员；
4. 删除 `_repo.architecture_api()` 与 `selftest_architecture.py`；
5. `git rm -r architecture`；
6. 删除 Architecture CI/gate 条目和专属 README 命令；
7. 删除不可重建的 `team/.gen/TEAM.md` 并修 live 引用。

W2 完成后源码树里不再有能构造 Architecture graph 或注册三工具的路径。

### W3：重写 current canon 与问答路由

按 §5.4 更新 current design。六轴说明只在 `system-model.md` 保留；不要把六轴表再复制到 ADR、role、skill
或 YAML。

同步 `/brain` 规则和 `oc-cockpit` 描述：系统设计问题由 `oc-revolution` 直接读当前 repo 的 canon、ADR 与
代码，业务查询仍由 `oc-cockpit` 使用 typed Brain tools。`architect` 的现有职责不变。

### W4：按依赖顺序重生成

严格按 §7 执行，审查每一级 diff 后再进入下一级。禁止为了让 drift gate 绿而直接编辑生成物。

### W5：全量验证与负向验收

完成 §8 的离线 gate、标识符退出门、golden questions 和 clean diff 审查。最终 PR 不部署，但必须证明
生成 release 可以由 Distribution 解析和打包。

---

## 7. 唯一正确的重生成顺序

```text
Domain 源
  → DomainSurfaceCatalog
  → AgentProfileRelease

Brain 源/SurfaceRegistry
  → McpClientManifest
  → semantic inventory
  → Cockpit generated contract

AgentProfileRelease + McpClientManifest
  → Distribution release

design frontmatter
  → design/ADR index
```

执行命令：

```bash
# 1. Domain 发布面：Architecture 从 10 个 owner 中消失
python3 domain/ops/compile-surfaces.py

# 2. Agent 身份：system-architect 及其 content blobs 自动消失
python3 agent-profile/ops/compile.py

# 3. Brain wire：三个工具消失，infra_query 保留
python3 brain-mcp/ops/compile-client-manifest.py

# 4. 语义包与 inventory：前者验证现有 cards，后者刷新当前工具/命令/design 清单
python3 brain-mcp/app/semantic/compiler/validate.py
python3 brain-mcp/app/semantic/compiler/build.py
python3 brain-mcp/app/semantic/compiler/inventory.py

# 5. Cockpit 闭集由 persona 重新投影
python3 tools/gen-cockpit-artifacts.py

# 6. 三种目标 release 只消费新的 Profile + Manifest
python3 distribution/package/build_release.py

# 7. 文档索引
python3 docs/adr/scripts/gen-design-index.py docs/design
python3 docs/adr/scripts/gen-adr-index.py docs/adr
```

AgentProfile compiler 会清理由已删除 policy/skill 对应的旧 content-addressed blob；不要预先猜哈希手工删。
Distribution tarball 是被跟踪制品，必须随新 release 提交。

---

## 8. 验收矩阵

### 8.1 结构与 drift

```bash
test ! -e architecture
python3 domain/ops/compile-surfaces.py --check
python3 domain/tests/selftest_surface_v2.py
python3 domain/ops/selftest_domain_kernel.py

python3 agent-profile/ops/compile.py --check
python3 agent-profile/ops/validate.py

python3 brain-mcp/ops/compile-client-manifest.py --check
python3 brain-mcp/app/semantic/compiler/validate.py
python3 brain-mcp/app/semantic/compiler/build.py --check
python3 brain-mcp/app/semantic/compiler/inventory.py --check
python3 tools/gen-cockpit-artifacts.py --check

python3 distribution/tests/selftest_v2.py
python3 distribution/tests/selftest_squad_policy.py
python3 runner/tests/selftest_release.py
python3 tools/verification/check_agent_interface_dependencies.py
python3 docs/adr/scripts/validate-adr.py docs/adr
```

### 8.2 Brain 与总 gate

```bash
bash brain-mcp/run-selftests.sh
python3 tools/verification/agent_interface_gate.py offline
bash e2e/run.sh audit
```

如果环境允许安装级验证，再跑：

```bash
python3 distribution/tests/selftest_native_install.py
```

本轮不要求 live 模型 E2E 或远端部署；它们属于合并后的发布验收。若实现者同时被明确授权部署，再按
现有 release gate 继续，不要把部署混进本计划默认范围。

### 8.3 标识符退出门

以下查询在**当前源码、current design、生成物与测试**中必须为零；历史 ADR、已完成 brief/handoff 可以
命中，但必须能解释其历史属性：

```bash
git grep -n -E 'domain://architecture|architecture_(map|locate|impact)|ArchitectureManager|system-architect' -- \
  ':!docs/adr/0102-architecture-as-queryable-system-model.md' \
  ':!docs/handoff/**' ':!docs/briefs/**'

git grep -n -E 'architecture/(core|materialize|architecture-ops)|brain-mcp/app/architecture_api.py' -- \
  ':!docs/adr/0102-architecture-as-queryable-system-model.md' \
  ':!docs/handoff/**' ':!docs/briefs/**'
```

额外机器断言：

```bash
python3 - <<'PY'
import json

domains = json.load(open('.gen/domain-surfaces.v2.json', encoding='utf-8'))['domains']
assert len(domains) == 9
assert all(item['ref'] != 'domain://architecture' for item in domains)

manifest = json.load(open('.gen/mcp-client-manifest.v1.json', encoding='utf-8'))
wire = {item['wire_name'] for item in manifest['operations']}
assert 'infra_query' in wire
assert not {'architecture_map', 'architecture_locate', 'architecture_impact'} & wire

profiles = json.load(open('agent-profile/.gen/release/catalog.json', encoding='utf-8'))['profiles']
refs = {item['ref'] for item in profiles}
assert 'profile://system/system-architect' not in refs
PY
```

实现时先按实际 JSON schema 核对字段名；若 release 外壳字段发生了新版本升级，只调整断言的读取路径，
不改变这三个语义断言。

### 8.4 Golden questions

由一个没有读过本 plan 的 Agent 在干净 session 中回答下列问题。答案必须引用 current canon、DomainSurface
或代码边界，不能引用已删除系统图：

1. **Agent Profile 归谁，Distribution 依赖什么？**
   - 期望：Agent Profile 独立拥有身份发布；Distribution 只消费 AgentProfileRelease 与
     McpClientManifest。
2. **Context 是否一级 Domain？**
   - 期望：不是。它是共享宿主协议与确定性编译面，事实仍归各 owner。
3. **Runner 与 Card/lease authority 是什么关系？**
   - 期望：Runner 是 hand-neutral Supervisor/Driver；Backlog + principal `oc.db` 持有 Card/lease/run
     authority，Runner 不拥有终态。
4. **WorkItem 的业务事实、运行状态和正文分别住哪？**
   - 期望：WorkItem owner 持业务语义；principal `oc.db` 持 WorkItem/lease/run-event 等状态；正文与
     durable artifact 按 Storage/Context 协议定位，不能回答“都在 Architecture 图里”。
5. **改 Agent Profile 会影响哪些模块？**
   - 期望：从真实依赖链回答 AgentProfileRelease → Distribution package/install，并结合具体 diff 与
     dependency gate；不能用“一跳同轴节点”冒充影响分析。

这些问题全答对，才证明删除的不是“知识”，而是重复的知识容器。

---

## 9. 风险、回滚与不做事项

### 9.1 主要风险

| 风险 | 防线 |
|---|---|
| 拆混合包装器时误删 `infra_query` | W1 先独立注册；manifest 与 wire fixture 正向断言保留 |
| 生成物残留旧 Profile/tool | 严格生成顺序 + drift gate + 标识符退出门 |
| 文档仍把 Architecture 当 current owner | current canon 逐篇更新 + design index + golden questions |
| 为补 locate 又造第二套表 | 本轮禁止替代 catalog；系统问题直接读 owner/canon |
| 历史 ADR 被改写失真 | 只改生命周期和 superseding 关系，保留 ADR 0102 正文 |
| Cockpit 能力描述大于真实工具面 | 收窄 `oc-cockpit` 描述；系统问题路由 `oc-revolution` |
| 工具数变化造成脆弱精确计数测试失败 | 更新集合语义和必要断言，不继续维护无业务意义的旧数字 |

### 9.2 回滚

本轮没有业务数据迁移、schema migration 或不可逆外部写。合并前回滚就是撤销实现 commit；合并后若发现
严重回归，revert 整个退休 PR，并从恢复后的两个 release 输入重新生成 Distribution 制品。

不要只恢复三个工具的 manifest/fixture 而不恢复 Domain/Profile 源，那会制造无法重建的发布物。

### 9.3 明确不做

- 不新建 `system-catalog/`、`system-model/`、`architecture-v2/`；
- 不把 Architecture 并入 `domain/`、`brain-mcp/`、`agent-profile/` 或 `team/`；
- 不保留 deprecated tool alias 或空目录墓碑；Git/ADR 已经承担历史；
- 不把 design 文档解析成新的运行时 graph；
- 不把 `architecture_impact` 改名后继续提供；
- 不删除 `architect`、`oc-revolution`、架构评审 skill 或 `infra_query`；
- 不趁机重构其他 9 个 Domain、Domain discovery 机制或 Distribution 协议；
- 不在本 PR 部署生产服务或改真实安装 ledger，除非另有明确授权。

---

## 10. Definition of Done

只有下列全部满足，实施 agent 才能报告完成：

- [ ] 新 accepted ADR 已取代 ADR 0102，ADR 索引已刷新；
- [ ] 顶层 `architecture/` 不存在；
- [ ] DomainSurfaceCatalog 恰好 9 个 owner，无 `domain://architecture`；
- [ ] AgentProfileRelease 无 `system-architect`、其 policy/skill 和孤儿 blob；
- [ ] McpClientManifest、semantic inventory、Cockpit contract 无三个 Architecture 工具；
- [ ] `infra_query` 仍存在、仍来自 InfraManager、只注册一次；
- [ ] Distribution 三目标 release 已由新 Profile + Manifest 重建并通过契约测试；
- [ ] Architecture 两条专属 gate 和 CI path 已删除，剩余总 gate 全绿；
- [ ] current design 统一为 9 个 Domain owner、6 个 typed Manager Domain；
- [ ] 六轴只在 `system-model.md` 作为解释视角，不存在第二份 YAML 声明；
- [ ] `system-architect` 职责没有换名复活；系统演进与具体设计分别落 `oc-revolution` / `architect`；
- [ ] `team/.gen/TEAM.md` 幽灵投影已删除，live 引用已改到现行 Team truth/projection；
- [ ] 标识符退出门只有明确允许的历史命中；
- [ ] 五个 golden questions 均可从现行 authority 得到准确答案；
- [ ] `git status` 只包含本计划范围内变更，没有吸收用户未跟踪报告或其他脏改动；
- [ ] PR 描述附基线 SHA、生成顺序、gate receipt、标识符退出结果和回滚方式。

完成后的系统不再有“系统的系统”这一层。事实留在产生它的模块，发布物只做确定性投影，设计 canon 负责
解释跨模块判断，Agent 在真正需要时读取这些 authority。这样删除的是一套重复真相和伪精确查询，不是
系统的可理解性。
