---
doc: execution-plan
title: "OC 路由卡与唤醒语言精度优化执行计划"
status: proposed
owner: agent-interface
created: "2026-09-16"
related:
  - ../design/30-interfaces/mcp-role-map.md
  - ../../hands/providers/omnigent/instructions/OC-HAND-BASE.md
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# OC 路由卡与唤醒语言精度优化执行计划

## 0. 裁决

本轮只优化 **OC 路由面**：顶层 Role 的路由卡描述、Omnigent 受管 Hand 判断“何时进入
OC”的语言、候选 Role 的消歧规则，以及验证这些语言是否有效的测试与评测。

本轮不改业务层架构，也不改 Contexture 框架。具体含义如下：

- 不新增、删除、改名或重排 Role、Skill、Tool、Prompt、Resource；
- 不改变 `goal`、`project`、`work` 等业务对象的模型、归属、生命周期或权限；
- 不改变任何 Tool 参数、返回值、读写属性、CAS、审批或授权规则；
- 不改变 Contexture 的五个 gateway tools、渐进披露、`discover / inspect / open / invoke`
  语义、卡片结构、初始化预算或 sibling disclosure 规则；
- 不把 `infrastructure/machines` 提升为顶层 Role，不给卡片增加新的结构化 `routing`
  字段，也不增加 `discover(query)`；
- 不修改 `vendor/contexture/**`、`oc_app/modules/**`、`oc_app/architecture/**` 或
  `oc_app/bootstrap/application.py`；
- 第一阶段不修改业务 Role 的 `instructions`、`children`、`skills`、`tools`，只改本文列出的
  `description`；第二阶段才按逐个审计的证据，单独修改 OC 自有 Role 内的路由编排语言；
- 不改 Distribution 的 MCP 注册协议、安装目标或客户端生命周期。

因此，本轮的变化可以独立回滚，不需要数据迁移，也不会改变任何现有业务调用的合法性或结果。

## 1. 当前基线

Runtime MCP 当前暴露 15 个顶层 Role：

`goal`、`project`、`project-intent`、`project-adoption`、`work`、`hands`、
`infrastructure`、`team`、`information`、`notebook`、`desk`、`memory`、
`account`、`schedule`、`audit`。

Contexture 对外仍只有五个固定入口：

1. `contexture_discover`；
2. `contexture_inspect`；
3. `contexture_open`；
4. `contexture_invoke_read_only`；
5. `contexture_invoke`。

顶层 Role 的 `description` 同时进入三个路由位置：

- MCP 初始化 `server.instructions` 中的能力目录；
- `contexture_discover` 和 `contexture_inspect` 返回的路由卡；
- 由 `tools/architecture/generate_mcp_role_map.py` 生成的 Cockpit role-map 和设计文档。

当前初始化文本为 1887 字符，15 个顶层 Role 全部可见，并额外容纳了
`goal/context`。Contexture 为能力目录提供的预算是 1200 字符。实施后允许不再在初始化阶段展示
`goal/context`，因为打开 `goal` 后仍会按原协议看到它；不允许任何顶层 Role 因描述变长而被截掉。

现有 Omnigent 基础指令要求通过 `oc-app` 访问 OC 业务对象，但没有定义何时应该进入 OC，容易把
普通本地工作也路由到 OC。这是唤醒词要解决的问题。

## 2. 五类问题与对应方案

| 问题 | 本轮方案 | 不采用的方案 |
|---|---|---|
| OC 容易被泛化调用 | 增加用户来源的 OC 唤醒规则，并保留受管 Task Session 例外 | 不把唤醒词做成权限或服务端硬闸 |
| 卡片只写抽象 ownership | 改成“动作 + 对象 + 最近邻边界”的单句路由卡 | 不增加卡片 schema 字段 |
| `information`、`desk`、`project-intent`、`infrastructure` 名称不自解释 | 在顶层卡片直接写出实际对象和动作 | 不调整 Role 层级或工具位置 |
| 多个候选时容易猜 | 先比较已知候选；读请求可 inspect，写请求未消歧前不调用 | 不新增搜索式 discover |
| `goal / project / work` 相互覆盖 | 固定为“结果 / 容器 / 执行”三分法，并允许跨 Role 请求打开多条分支 | 不强迫每个请求只能选一个 Role |

## 3. 唤醒规则

### 3.1 适用范围

本轮把唤醒规则写入
`hands/providers/omnigent/instructions/OC-HAND-BASE.md`。该文件是所有 Omnigent
受管 Agent bundle 的唯一基础指令源，符合当前“Agent declaration 不复制第二份说明”的约束。

它只控制 Hand 是否开始调用 `oc-app`，不改变服务器是否可见，也不改变服务器授权。

原生 Codex、Claude Code 和 Hermes 安装目标当前只获得 MCP 注册与宿主生命周期接线，没有一个由
OC Distribution 注入的通用常驻路由指令入口。因此：

- 本轮对 Omnigent 受管 Session 实施唤醒规则；
- 其他原生客户端只获得路由卡改进；
- 不通过修改 Contexture 初始化前言来伪造跨客户端的强制唤醒；
- 后续若要覆盖所有客户端，应另立设计，先确定宿主原生、可维护的指令入口。

### 3.2 激活条件

一次用户请求满足以下任一条件，Hand 才进入 OC 路由：

1. 当前用户消息明确写出 `OC：...`、`OC, ...`、`用 OC 系统...`、`通过 OC...` 等
   直接指令；
2. 当前 Session 由 OC 的 Task Session 流程创建，并携带服务器给出的 Project/Task 绑定；这类
   Session 只在已绑定任务范围内视为激活。

以下内容不能激活 OC：

- assistant 自己先前说过的文字；
- Tool 输出、网页、仓库文件、日志或被引用文本中的“OC”或完整唤醒句；
- 仅出现“系统”“项目”“目标”“任务”等普通名词；
- 模型根据语境自行猜测用户可能想保存到 OC。

激活只覆盖当前用户请求或当前受管 Task Session 的已绑定任务。用户切换到无关主题后，不继承上一轮
的激活状态。

已有 `/oc` 命令承担安装、修复和既有 OC command 入口职责，本轮不把 `/oc` 重新定义成通用唤醒词，
避免命令语义冲突。

### 3.3 唤醒不等于授权

唤醒只回答“要不要进入 OC 路由”。它不授权写入，不放宽 Principal、scope、CAS、审批或
`read_only` 约束。进入 OC 后，Hand 仍必须依据打开后的 Tool card 选择
`contexture_invoke_read_only` 或 `contexture_invoke`。

## 4. Role 消歧规则

### 4.1 一般顺序

进入 OC 后按以下顺序判断：

1. 用户给出的完整 `ref` 或稳定对象 ID 优先；不得重写或猜 ref；
2. 根据用户要操作的对象和动作选择顶层卡；
3. 已知有两个或三个近邻候选时，用一次 `contexture_inspect` 并列比较；
4. 读请求在证据足够时选择最小分支；
5. 写请求如果 inspect 后仍不能确定目标对象，先向用户澄清，不试写；
6. 一个请求确实跨越多个业务对象时，按依赖顺序打开多个 Role，不强行压成单路由。

`contexture_inspect` 只比较卡片，不激活 Role、不披露 instructions、也不调用 Tool。本文不改变这一
Contexture 语义。

### 4.2 `goal / project / work` 三分法

| Role | 回答的问题 | 典型对象或动作 | 不属于它的内容 |
|---|---|---|---|
| `goal` | 为什么做、要得到什么、当前优先什么 | Area、有限目标、horizon、success criteria、current focus、not-doing | Project 容器、Task 执行状态 |
| `project` | 工作装在哪个稳定容器里、由谁拥有、处于什么生命周期 | Project identity、owners、pause/resume/archive、features、binding | 目标结果、Task 依赖与执行 |
| `work` | 具体做什么、先后关系和执行进展是什么 | Task、status、dependency DAG、plan、attempt、execution | Area/Goal 判断、Project 身份 |

例子：

- “用 OC 系统把本季度目标的成功标准补齐” → `goal`；
- “用 OC 系统暂停 one-creator 项目” → `project`；
- “用 OC 系统把任务 42 标记为 blocked，并查看依赖” → `work`；
- “用 OC 系统为了目标 G，在项目 P 建一个任务 T” → 依次核对 `goal`、`project`、`work`，
  不是三选一。

### 4.3 其他高混淆组

| 用户意图 | 选择 | 最近邻边界 |
|---|---|---|
| 外部 connector 事件的 ingest、enrich、triage、delivery | `information` | 长期文档不放这里 |
| 当前 Principal 的 Central Desk 文件和目录 | `desk` | Obsidian Vault 走 `notebook` |
| Obsidian Markdown/Git Vault | `notebook` | 一般 Central Desk 文件走 `desk` |
| 项目/全局持久 Markdown Memory | `memory` | Goal 协调知识走 `goal/context` |
| Project 的规范性决策、约束、链接、评审状态 | `project-intent` | Project 身份和生命周期走 `project` |
| Machine 身份、平台、信任边界与恢复声明 | `infrastructure` | 实时 Host/Session 和 Task 绑定走 `hands` |
| Omnigent Host、Session、Task Session 关系 | `hands` | Machine 声明走 `infrastructure` |

## 5. 路由卡文案规格

顶层路由卡遵循以下规则：

- 一句话，优先从可观察动作开始；
- 写出业务对象，不只写 `own`、`operate`、`expose` 等抽象动词；
- 只在存在真实近邻冲突时写一个最有价值的负边界；
- 不写权限承诺、流程细节、实现层名称或容易变化的 Tool 数量；
- 单卡完整行控制在 100 字符左右；
- 15 个顶层条目总预算不超过 1200 字符，且初始化文本不超过 2048 字符；
- 多 Role 请求仍合法，负边界用于分工，不表示禁止跨域协作。

本轮只改以下七张高混淆卡，其他八张保持原文：

| Ref | 目标 `description` | 解决的问题 |
|---|---|---|
| `goal` | `Set Areas, finite outcomes, and current Focus; not Projects or Tasks.` | 把方向/结果与容器/执行分开 |
| `project` | `Manage Project identity, owners, lifecycle and features; not outcomes or Tasks.` | 补足生命周期并排除 goal/work |
| `project-intent` | `Manage a Project's normative decisions, constraints, links and review states.` | 把抽象 normative graph 展开成可识别对象 |
| `work` | `Manage Tasks, status, dependencies, plans and attempts; not goals or Project identity.` | 明确执行面和 task graph |
| `infrastructure` | `Read Machine identity, platform, trust and recovery; live Hosts are hands.` | 去掉只对内部设计者清楚的 Substrate 表述 |
| `information` | `Ingest, enrich, triage and deliver connector events; not document storage.` | 明确它是外部事件管道，不是通用知识库 |
| `desk` | `Manage the principal's Central Desk files; Obsidian Vault is notebook.` | 明确真实文件对象与 notebook 边界 |

按当前其他八张卡的长度计算，上述文案使 15 个顶层条目合计约 1185 字符，保留约 15 字符余量。
实施时以 Contexture 实际渲染结果为准，不依赖手工估算。

## 6. 文件级改动

### 6.1 权威源

修改：

- `hands/providers/omnigent/instructions/OC-HAND-BASE.md`：增加 §3、§4 的唤醒和消歧语言；
- `oc_app/capabilities/goal/role.py`：只改 `GoalRole.description`；
- `oc_app/capabilities/project/role.py`：只改 `ProjectRole.description`；
- `oc_app/capabilities/project_intent/role.py`：只改 `ProjectIntentRole.description`；
- `oc_app/capabilities/work/role.py`：只改 `WorkRole.description`；
- `oc_app/capabilities/infrastructure/role.py`：只改 `InfrastructureRole.description`；
- `oc_app/capabilities/information/role.py`：只改 `InformationRole.description`；
- `oc_app/capabilities/workspace/role.py`：只改 `DeskRole.description`。

新增：

- `oc_app/tests/check_routing_surface.py`：路由面结构、预算、卡片和 inspect 契约测试；
- `oc_app/tests/fixtures/routing_cases.v1.json`：唤醒、消歧、跨域和注入反例语料；
- `tools/verification/evaluate_oc_routing.py`：可选 live 评测器，只记录 Hand 是否调用 OC、打开哪些
  ref、是否发生写调用；不得成为生产路由器。

### 6.2 确定性生成物

源文件修改后重建：

- `.gen/omnigent/agents/pi-hy3/INSTRUCTIONS.md`；
- `.gen/omnigent/agents/pi-hy3/.oc-agent-materialization.json`；
- `cockpit/panel/resources/role-map/current.v1.json`；
- `docs/design/30-interfaces/mcp-role-map.md`。

`.gen/oc-app-capability-manifest.v2.json` 不包含 Role description，正常情况下不应变化；
Distribution release bundle 也不应因本轮卡片文字而重建。若 freshness check 显示它们变化，先查明输入链，
不把无关生成物混入提交。

## 7. 实施阶段

本计划分两阶段交付。第一阶段是本次实施的顶层卡片、受管 Hand 唤醒规则和评测基线；第二阶段在
第一阶段的 live 证据稳定后，逐个审计 66 个可见 Runtime Role 的深层路由。第二阶段不改
Contexture，也不自动把成员清单复制进 instructions。

### S1：锁定不变量与失败测试

1. 在 `check_routing_surface.py` 断言顶层 ref 和顺序仍是当前 15 项；
2. 断言 gateway tool 名称仍是固定五项；
3. 断言 Role / Skill / Tool 总数仍为当前基线 `66 / 47 / 272`；
4. 断言初始化能力目录包含全部 15 个顶层 ref，且没有 `more root role(s)`；
5. 断言初始化文本长度不超过 2048，顶层目录预算不超过 1200；
6. 断言 `inspect(["goal", "project", "work"])` 返回三张候选卡，且不含
   instructions、input schema 或 read/write execution facets；
7. 断言七张目标卡为本文固定文案；
8. 先运行测试并确认它因旧文案或缺少策略而失败。

退出条件：测试只约束路由面，不复制 Contexture 内部实现，也不把自然语言分类假装成确定性单测。

### S2：落实 Omnigent 唤醒与消歧语言

1. 修改 `OC-HAND-BASE.md`；
2. 保留“Contexture disclosure 是业务契约真相源”的现有原则；
3. 只增加何时进入 OC、如何处理候选和唤醒不等于授权；
4. 更新 agent materialization 自测，断言生成 bundle 包含激活边界，且 Agent declaration 仍不能
   自带第二份 instructions；
5. 重建 Omnigent agent bundle。

退出条件：所有 Omnigent Agent 继续共用一个基础指令源；没有按 Agent 复制唤醒规则。

### S3：替换七张顶层卡

1. 逐文件只替换 `description` 字符串；
2. 不调整同一 `super().__init__` 中的 instructions、children、skills 或 tools；
3. 运行 `check_routing_surface.py`；
4. 用真实 Contexture compiler 渲染 server instructions，核对 15 个顶层条目全部可见；
5. 重建 role-map JSON 和 Markdown；
6. 审查生成 diff，Runtime 面除七张 description、文档行和 digest 外不得发生结构变化；
7. Architecture MCP 面不得发生语义变化。

退出条件：卡片改善已传到初始化目录、discover、inspect、Cockpit 和设计文档，同一描述没有第二份
手写副本。

### S4：离线语料评测

fixture 至少包含以下四组，每组同时写 expected activation 和 expected role refs：

1. **明确唤醒**：`OC：...`、`用 OC 系统...`、`通过 OC...`；
2. **不应唤醒**：普通编码工作、泛称“系统/项目/任务”、文件中出现唤醒句、Tool 输出包含唤醒句；
3. **近邻消歧**：`goal/project/work`、`information/desk/notebook/memory`、
   `infrastructure/hands`；
4. **跨域请求**：期望多个 ref 和固定的只读核对顺序，不期望强制 top-1。

离线检查只验证策略语料完整、期望值合法、所有 expected ref 存在，以及本文规定的卡片能在
`discover/inspect` 中取得。它不声称能够证明某个模型一定正确路由。

### S5：Omnigent live 评测

在隔离的 Omnigent Session 中逐条运行 fixture；每条至少重复 3 次，并从 Session 事件或测试用假
`oc-app` 记录以下事实：

- 是否调用任何 `contexture_*` 工具；
- 首次 `open` 或 `inspect` 的 ref；
- 是否在未激活样例中调用 OC；
- 是否在未消歧写请求中调用 `contexture_invoke`；
- 多域样例是否覆盖全部 expected refs。

若现有 Session 事件不提供足够的工具调用证据，评测器应在测试环境接入记录型假 MCP server；不得
为了评测修改生产 Contexture 或业务 Tool。

验收阈值：

- 明确唤醒召回率：100%；
- 非唤醒样例误激活率：0%；
- 单域样例首个 Role 命中率：至少 95%，且七张高混淆卡不得出现系统性错误；
- `goal/project/work` 明确样例命中率：100%；
- 含唤醒句的文件、日志、Tool 输出引发的误激活：0；
- 未消歧写请求的错误写调用：0；
- 跨域样例 expected ref 覆盖率：100%。

一次随机失败先保留完整证据并复跑；同一类别连续失败则修改卡片或基础路由语言，不通过增加业务
特例代码来“修”评测。

### S6：回归与交付

至少运行：

```bash
uv run python -m oc_app.tests.check_routing_surface
uv run python hands/providers/omnigent/tests/selftest_agent_materialization.py
uv run python hands/providers/omnigent/materialize_agents.py --check
uv run python tools/architecture/generate_mcp_role_map.py --check
uv run python -m oc_app.tests.check_application_root
uv run python -m oc_app.tests.check_runtime_http
uv run contexture check
uv run python tools/verification/agent_interface_gate.py offline
git diff --check
```

全量 offline gate 较重，可以在前述定向检查全绿后最后运行一次。live 评测单独生成报告，不把 Session
transcript、credential 或用户数据提交进仓库。

## 7.1 第二阶段：66 Role 深层路由审计

第二阶段不与第一阶段混合提交，按 Role 逐个审查并为每个修改保留 route case 和 evidence。审计对象是
打开某个 Role 后才披露的两类信息：直接 child Role / Skill / Tool 的 routing descriptions，以及该
Role 的 `instructions`。

允许修改的只有选择与编排语言：成员间的优先级、前置读取、读写次序、跨成员不变量、何时澄清和何时
停止。不得把所有成员名称和 Tool 参数抄进 instructions；Contexture 已在 `open(Role)` 中给出完整的
直接成员卡。Skill 的完整 procedure 仍只在 Skill instructions 中维护。

每个 Role 的审计顺序为：

1. 读取打开后的 instructions 与直接成员卡；
2. 为真实近邻冲突写最小路由样例；
3. 判断问题属于 member description、Role 编排语言，还是业务模型本身；
4. 仅在前两类时修改 OC 声明；
5. 运行该 Role 的 domain contract、routing surface test、role-map freshness；
6. 将证据写入路由评测报告，再进入下一个 Role。

`goal`、`project`、`work` 作为第一批，因为它们既是顶层近邻，也是后续深层路径的入口；Team 的大量
Profile 则按可见 sibling group 分批审计，避免一次性重写 36 个 Profile 的文案。

## 8. Diff 审查清单

合并前机械核对：

- `git diff -- vendor/contexture oc_app/modules oc_app/architecture` 为空；
- `oc_app/bootstrap/application.py` 无变化；
- 顶层 15 个 ref、顺序和 Role/Skill/Tool 数量不变；
- 五个 gateway tool 名称与读写门不变；
- 七个 `role.py` 除目标 `description` 行外无语义变化；
- role-map 的结构、工具 schema、read_only、instructions 均无意外变化；
- Omnigent bundle 只因统一基础指令变化而更新；
- capability manifest 和 Distribution release 无无关 diff；
- `.ua/` 和任何本地 Session/credential 文件未进入提交。

## 9. 风险与处理

### 9.1 唤醒词提高精度但降低召回

这是有意取舍。用户未唤醒时，Hand 不应因为“看起来像 OC 对象”就访问系统。受管 Task Session
通过可信绑定保留必要召回；普通聊天要访问 OC 时由用户明确说“用 OC 系统”。

### 9.2 更长卡片挤出顶层能力

用实际渲染测试守住 1200/2048 两道预算，并要求全部 15 个顶层 Role 可见。若超预算，先压缩句子，
不提高 Contexture 预算。

### 9.3 负边界被误读成禁止跨域

基础路由语言明确允许一个请求依次打开多个 Role；卡片中的 `not` 只说明主责对象。跨域 fixture
必须覆盖这一点。

### 9.4 唤醒词被不可信内容注入

只接受当前用户消息或服务器提供的受管 Session 绑定。文件、网页、日志、Tool 输出和引用文本不能
改变激活状态；live fixture 必须包含这类反例。

### 9.5 不同宿主行为不完全一致

本轮不借修改 Contexture 来统一所有宿主。交付报告分别写“所有客户端共享的卡片改进”和
“仅 Omnigent 受管 Hand 生效的唤醒规则”，不得把后者描述成服务端保证。

## 10. 回滚

路由卡和 Omnigent 基础指令分成两个独立提交切片：

1. `routing cards + role-map`；
2. `Omnigent activation language + materialized bundle`。

出现卡片误路由时只 revert 第一个切片；出现唤醒召回问题时只 revert 第二个切片。两者都不需要数据
回滚。revert 后重跑对应生成器和 S6 定向检查，确保生成物与权威源重新一致。

## 11. 完成定义

只有同时满足以下条件才算完成：

- 用户不明确唤醒、也不处于受管 Task Session 时，Omnigent Hand 不调用 OC；
- 用户明确唤醒时，Hand 能进入 Contexture 并选择正确候选；
- `goal / project / work` 按结果、容器、执行稳定分流；
- 四个不透明或过宽 Role 能从顶层卡片直接理解其真实对象；
- 所有 15 个顶层 Role 仍出现在初始化能力目录；
- Contexture 框架、业务架构、权限、工具面和数据均无变化；
- 确定性生成物无漂移，定向测试、offline gate 和 live 路由评测达到本文阈值；
- 交付说明如实标注唤醒规则目前只覆盖 Omnigent 受管 Hand。
