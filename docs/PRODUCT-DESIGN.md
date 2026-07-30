---
doc: product-design
title: "OC Cockpit 产品设计 — 收件箱 / 运行 / 记录 / 地图 + Task Plane + 全局意图栏"
status: current
date: 2026-07-28
authority:
  - "one-creator: CLAUDE.md"
  - "one-creator: docs/design/concept-hierarchy.md"
  - "one-creator: docs/design/opc-cockpit.md"
  - "one-creator: docs/design/cockpit-consult-plane.md"
  - "one-creator: docs/design/command-surface.md"
  - "one-creator: docs/design/task-plane.md"
  - "one-creator: docs/adr/0072-cross-domain-tunnel-replaces-bus-as-primary-path.md"
  - "one-creator: docs/adr/0076-area-goal-two-horizons-content-domains-gap-cards.md"
  - "one-creator: docs/adr/0077-a2a-task-plane-peer-agents-brain-mcp-control-kernel.md"
execution: "PRODUCT-EXECUTION-PLAN.md"
---

# OC Cockpit 产品重构提案

## 0. 这份文档裁决什么

本文只裁决 **OC Cockpit 的人分辨率产品面**:

1. 创始人或合作伙伴打开页面后,先看到什么、去哪里、怎么发起动作。
2. 现有五频道怎样从主导航退回上下文索引,而不丢失任何数据能力。
3. 本地/就近 LLM 与私域 profile 咨询如何分工、如何在 UI 上诚实呈现。
4. 一次人的意图如何经过预览、确认、运行、中断、回执与记忆沉淀形成闭环。
5. 哪些实现属于 `oc-cockpit`,哪些必须留在 `one-creator` 的私域真相层。

本文**不新增业务真相源**,不修改 one-creator 的概念层级,也不把 Cockpit 变成新的编排器。
P0–P8 已实施;Task Plane consumer 已 tasks-first、terminal Task receipt 可生成人写 Memory 候选,
尚未部署且未触发 runs 退役门。系统权威仍是上方
`authority` 所列 one-creator 文档,本仓只定义人分辨率产品与消费契约。

## 1. 问题不是样式,而是产品结构

当前页面把系统的索引语言直接做成了用户的使用语言:

```text
消息 / 目标 / 项目 / 团队 / 基础设施
```

这套语言适合回答“事实属于哪里”,却不能完整回答用户进入座舱时真正要做的事:

```text
系统为什么找我?             ← 系统发起
系统正在替我做什么?         ← 过程
我想问什么 / 改什么 / 派什么? ← 人发起
刚才到底改变了什么?         ← 回执
未来应该记住什么?           ← 沉淀
```

因此当前前端即使信息正确,仍容易呈现为“资源盘点系统”:目标、项目、角色、机器都被组织成静态存量,
人的动作生命周期没有成为一等结构。

## 2. 核心重构

### 2.1 五频道保留,但改变产品角色

五频道不是同一种东西:

| 现有频道 | 新产品角色 | 说明 |
|---|---|---|
| 消息 | **收件箱** | 系统主动找人的中断面;纯投影,不持真相 |
| 目标 | 地图索引 | 为什么值得花注意力 |
| 项目 | 地图索引 | 注意力实际落在哪里 |
| 团队 | 地图索引 | 谁能做、缺什么语义能力 |
| 基础设施 | 地图索引 | 靠什么做、缺什么产能 |

消息甲板已经具备“按可行动性压缩 → 一次只交付一条 → 带证据与路由”的完整产品语义,
不再另造“当前局面”首页与它重复。其余四频道合并到一个**地图**入口,继续承担检索、理解、审计与选上下文。

### 2.2 页面按生命周期组织,动作不做 tab

顶层产品结构改为:

```text
收件箱 Inbox   系统 → 人:现在为什么找我
运行 Tasks     人 → 系统之后:哪些有状态工作在推进、球在谁手里
记录 Records   已发生:做成、改变、决定了什么
地图 Map       上下文:目标 / 项目 / 团队 / 基础设施
```

“问 / 定 / 派 / 控 / 记”是**动作种类**,不是页面。它们统一从跨页面常驻的意图栏发起。
同理,“命令”不是一个 tab:用户不应先进入“命令页”才能操作当前正在看的目标或项目。

### 2.3 产品公式

```text
OC Cockpit
  = 全局意图入口
  + 收件箱(系统发起)
  + 运行(过程)
  + 记录(结果)
  + 地图(上下文)
  + 记忆横切(未来编译)
```

## 3. 桌面端 Shell

```text
┌──────────────────────────────────────────────────────────────────────┐
│ 当前焦点 / 面包屑                  搜索跳转 ⌘P         系统状态      │
├─────────────┬──────────────────────────────────┬─────────────────────┤
│ 收件箱   3  │                                  │ OC 助手             │
│ 运行      2  │                                  │ 当前上下文 chips     │
│ 记录         │             当前页面             │                     │
│ 地图         │                                  │ 回答 / 咨询 / 草案   │
│   目标       │                                  │                     │
│   项目       │                                  │ 问或告诉 OC 做什么… │
│   团队       │                                  │                ⌘K  │
│   基础设施   │                                  │                     │
│              │                                  │                     │
│ 接入 / 账户  │                                  │                     │
└─────────────┴──────────────────────────────────┴─────────────────────┘
```

### 3.1 左栏

- 第一组:**收件箱 / 运行 / 记录**。这是人的工作生命周期。
- 第二组:**地图**,展开后是目标 / 项目 / 团队 / 基础设施四个索引。
- 第三组:**接入 / 账户**。它们是产品管理面,不参与注意力徽标。
- 徽标只表达“有多少项需要这个接收者介入”,库存数字不进左栏。

地图四域在桌面端展开为**资源对象索引**,但不强行做成同一种树:

| 域 | 稳定目录 | 默认深度 | 叶子对象 |
|---|---|---:|---|
| 目标体系 | Area → Goal | 1 | Area / Goal |
| 项目 | Category → Project | 2 | Project |
| 团队 | Division → Role | 2 | Role |
| 基础设施 | Machine → Hand → 机制 → 硬件 → 账号 | 1 | Infra capability |

- 箭头只展开/收起;文字只导航。手动展开状态留在本机,深链会强制露出对象祖先路径。
- Project 的 Area 是战略归属,不在左栏重复成第二棵 Area 树;Category 回答“这是什么项目”。
- Team Resource 是 Role 的多对多装备,从对象关系或资源目录进入,不塞到 Role 子树。
- Infra 的桶与拓扑层是正交镜头;左栏只用能力桶建索引,按层/缺口仍留在主视窗。
- 手机仍只保留收件箱 / 运行 / 地图三项底栏,不把桌面树压进底部导航。

### 3.2 顶栏

- 左侧保留从目标层派生的当前焦点;它是取景框,不是入口。
- 中部 `⌘P` 只做确定性搜索和导航,不调用 LLM、不执行动作。
- 右侧只显示快照新鲜度、隧道/源状态等座舱自身状态。
- 顶栏不再放第二个聊天输入框;点击“问系统”只聚焦右侧意图栏,避免两个输入入口。

### 3.3 右侧意图栏

现有 `ChatRail` 升级成跨页面常驻的 **Intent Rail**:

- 常驻的是入口,不是主动信息流;默认可收起,不挂未读徽标。
- 自动携带当前页面与当前选中对象,并把它们渲染成人读的上下文 chips。
- 同一个输入框接受问题和动作意图;输出必须落到闭集结果类型,不能只吐一段无法判断后果的散文。
- 宽屏可固定为 340–400px;中等屏幕改覆盖式 drawer;手机改全屏 bottom sheet。

P2 的 chips **只是在显示现有 `view + selection`**,不是新上下文系统:一个页面 chip + 至多一个选中对象 chip,
随页面切换自动更新,不可编辑。多对象手工添加要等 `ContextRef[]` 契约和权限裁剪明确后再做,不在第一刀里。

## 4. 四个页面

### 4.1 收件箱

**用户问题:**“系统现在为什么找我?”

现有消息甲板整体保留,包括:

- 主切分:等我拍板 / 该我知道 / 可忽略。
- 默认列表:先总览全部卡片;队列可显式切换为一次只交付一条。
- 四字段:摘要 / 证据 / 真正操作位置 / 到达后的指引。
- 本机分诊:收起 / 稍后;明确不冒充真相状态。
- 备好指令与记一条。

需要补的不是第二套首页,而是两种关联:

1. **来源关联**:这条消息属于哪个 Task;没有 Task 时属于哪个地图对象。
2. **处理关联**:用户采取动作后,跳到对应 Task 或生成一张变更回执,而不是只把消息从本机收起。

收件箱条目的主动作必须属于以下闭集:

```text
execute   本座舱能真实执行,点击后进入预览/确认
continue  回到产生它的 Task 继续处理
route     座舱不能执行,打开或复制专业控制面引用
inspect   只看证据
triage    仅本机收起/稍后,不改变事实
```

### 4.2 运行

**用户问题:**“系统正在替我做什么,下一步为什么还没发生?”

运行页的产品对象是 **WorkItem(工作项)**,不做传统 Kanban;A2A Task 是其 wire/storage 表示。
WorkItem 可以是 Agent 自建自做、平级委派,
也可以由 Hermes 协调;一级分组按**球在谁手里**:

| 分组 | 语义 | 人是否需要介入 |
|---|---|---|
| 等我 | 缺决定、授权或输入 | 是 |
| Agent 执行中 | Hermes / CC / Codex / workflow 等正在推进 | 否 |
| 等待外部 | 合作伙伴、第三方或另一台机器持球 | 通常否 |
| 失速 | 超过预期时间没有真实事件 | 可能 |

列表项只展示:

```text
一句目标 · A2A 状态/substate · 决策维度 · 持球者 · assigned Agent · 时间尺度 · 下一动作 · 结果/证据
```

##### 七个 label 维度分两组,只有一组上列表

WorkItem 是人分辨率对象,它在前端唯一该体现的是**让人一眼判出该先动哪个**。
所以七个维度不能平铺:

| 组 | 维度 | 回答什么 | 在哪里 |
|---|---|---|---|
| 决策 | 影响 / 紧迫度 / 风险 / 时间尺度 | 我现在该不该动它、先动哪个 | 列表行 + 详情 |
| 归档 | 性质 / 意图 / 来源 / 自由标签 | 事后怎么归类、从哪来 | 只在详情 |

- 列表行上只有影响/紧迫度/风险三个芯片,时间尺度进第二行 meta。
- 只有 `critical` / `high` / `immediate` / `soon` / `today` 这类**值本身就在喊"看我"**的才上色;
  全表上色 = 没有重点。
- 组内排序 = 影响 × 紧迫度,影响压过紧迫度("很急但无关紧要"排在"不急但会炸"后面)。
- **缺影响或紧迫度 = 未分级**,不参与排序、落组尾、并在行上自报"未分级" ——
  把未知编码成 0 会让没标的东西永远沉底、永远没人标,而人看到的还是一个自信的排序。

WorkItem **不做 board、不做拓扑**。看板列与 DAG 都是执行层的分辨率,只在 backend detail 出现。

#### 工作项详情

```text
标题 / A2A 状态 / 发起者 / assigned Agent / context

为什么做       关联目标与成功判据
当前在哪       持球者 + substate + 已等待多久
下一步         NextAction + 原生工作面
边界           constraints / 授权要求

Artifact       Task 正式产物或外部引用
事件时间线     只列 Task authority 的有序真实事件
证据           task / artifact / record / backend evidence
动作           继续 / 补信息 / 取消 / 改向 / 路由
```

#### Backend detail

Task 默认不暴露 Card/Run/DAG。仅当 `backendRef=infra://hermes-kanban` 时提供“查看 Hermes
执行图”,进入 Hermes WebUI;代码/终端、知识和领域细节分别去 CC/Codex、Notebook/Obsidian、
Idea Factory 等原生工作面。

Graph Engineering 只在 backend detail 落**当前节点附近的关键路径**,不把整张 DAG 画满屏:

- 节点必须有输入、输出、状态和证据。
- 边必须代表真实数据依赖;不传数据就不画边。
- verifier 与客观锚点作为节点证据展示,不靠 agent 自报“已完成”。
- 默认只画前一节点 / 当前节点 / 下一节点;完整图放到二级视图。

#### TaskProjection 目标契约(P7)

```ts
type A2ATaskState =
  | "TASK_STATE_UNSPECIFIED"
  | "TASK_STATE_SUBMITTED"
  | "TASK_STATE_WORKING"
  | "TASK_STATE_INPUT_REQUIRED"
  | "TASK_STATE_AUTH_REQUIRED"
  | "TASK_STATE_COMPLETED"
  | "TASK_STATE_FAILED"
  | "TASK_STATE_CANCELED"
  | "TASK_STATE_REJECTED";

type TaskExecutionProjection =
  | { kind: "direct" }
  | { kind: "backend"; backend: Ref; surface?: Ref; nativeEvidence: Ref[] }
  | { kind: "unknown" };

type AssignedAgentProjection =
  | { state: "known"; ref: Ref }
  | { state: "unknown" };

type CoordinatorProjection =
  | { state: "known"; ref: Ref }
  | { state: "none" }
  | { state: "unknown" };

interface TaskProjection {
  id: string;                    // opaque;Web 不解析
  context_id: string | null;
  title: string;
  objective?: string;
  project: Ref;
  goals: Ref[] | null;
  state: A2ATaskState;
  substate?: "queued" | "waiting-dependency" | "dependency-failed" | "stalled" | "waiting-agent" | "waiting-backend" | "waiting-external" | "unknown";
  holder: "human" | "agent" | "external" | "none" | "unknown";
  assigned_agent: AssignedAgentProjection;
  coordinator: CoordinatorProjection;
  success: string[] | null;
  constraints: string[] | null;
  next_action?: {
    actor: "human" | "agent" | "external";
    label: string;
    guide: string;
    command?: { name: string; args: Record<string, unknown> };
    surface?: Ref;
  };
  artifacts: Ref[] | null;
  evidence: Ref[];
  updated_at: string | null;
  execution: TaskExecutionProjection;
}
```

- `CockpitSnapshot.tasks:null` = Task 源未知/不可达;`[]` = 已查询且确认没有 Task。
- `success/artifacts/goals:null` = 源未知;`[]` = 权威确认没有。字段不以缺席偷渡未知。
- `coordinator.state=none` = 明确无主/平级;`unknown` = 拿不到,二者不可合并。
- `execution.kind=direct` = 合法无 backend;`unknown` = 拿不到,两者不可合并。
- `stalled` 只能由 Brain Task runtime/backend adapter 按权威阈值发出,Panel 不按时间自行猜。
- Partner projection 可删除 context/constraints/agent/backend native detail;Web 不承担权限裁剪。

### 4.3 记录

**用户问题:**“最近做成、改变、决定了什么?”

记录不是原始日志仓,而是**回执投影**:

| 回执类型 | 至少回答 |
|---|---|
| 回答 | 谁回答、依据什么、是否穿透私域 |
| 变更 | 改了什么、前后差异、权威写路径、结果 |
| 运行结果 | 原始意图、完成判据、结果、证据、失败原因 |
| 路由 | 为什么本座舱没执行、送到了哪里、是否有回报 |
| 记忆 | 沉淀了什么、落在哪、是否只是 runlog |

记录与记忆严格分开:

- **记录** = 发生过什么,可审计、可检索。
- **记忆** = 哪些结论应影响未来跨任务决策,有界精选。
- 记录可建议“沉淀为记忆”,但不能自动把所有过程灌进注入层。

**现行可用性边界:**P5A/P5B 已落 metadata-only 权威索引:one-creator 保存 receipt id/type/time/actor/outcome
与语义引用,Cockpit 跨刷新只读投影;浏览器 sessionStorage 仍不是历史真相。它不等于 runlog:
回答、卡片、result 与记忆正文继续留在原系统。当前已覆盖回答、声明应用、Run 落卡与
Hermes `task_runs` 终态回执。Task Plane 迁移后,Task terminal receipt 才是系统级结果;Run receipt
保留为 backend evidence。completed Task 可生成 project memory 候选,但正文必须由人填写并确认。

### 4.4 地图

**用户问题:**“系统里有什么,这个对象与其他东西怎样关联?”

地图包含四个索引:

```text
目标 / 项目 / 团队 / 基础设施
```

现有四个域页面先原样迁入,随后把默认视图从库存表改成**对象页**:

```text
对象一句话
当前 gap
与其他索引的关系
相关 Tasks
相关消息
最近回执
相关记忆指针
证据 / 原始存量(二级)
```

例:选中一个目标时,同页显示它关联的项目、需要的团队能力、承重的基础设施、相关运行与最近消息;
而不是让人依次切四个 tab 自己在脑内 join。

表格没有被禁止。它只降为“原始存量 / 审计”镜头,不再承担默认产品叙事。

#### 可寻址对象页

地图中的叶子不是筛选结果终点,而是可寻址对象。统一地址为:

```text
obj=area:<slug> | goal:<slug> | project:<slug> | role:<name>
  | team-resource:<name> | infra:<name>
```

同一对象从左栏、总览表、矩阵或关系区进入时,必须落到同一个对象页。对象页固定回答:

```text
它是谁             类型 / 标题 / ID / 状态
为什么存在         why / description / does / recover_how
当前缺什么         唯一最高优先级 Gap
自身是什么         对象本身的基本字段
与谁相连           上下游对象,每项可继续下钻
现在发生什么       相关 Task / 消息 / 回执 / 实例
真相在哪里         声明或权威引用
```

Category / Division / Infra Bucket / Layer 是分组或镜头,不是元对象。Team/Infra 原有详情抽屉
已退出:对象详情只有一份归属,不同时维护“抽屉版”与“页面版”。右侧意图栏自动携带 typed
对象标识,服务端校验类型与当前域一致后再编译成 `ContextRef`。

当前仍是开发阶段,资源对象契约**不做旧版本兼容降级**:

- Area 必须有 `why + standard`;Goal 必须有 `why + success`。
- Founder Team 源必须有 `team.portal` 的四个镜头;角色计数不能冒充对象视图。
- 缺 `boards` 不得借整仓 pipeline 冒充单项目计数。
- 源失败就显示不可用并修源。Partner 的构造式权限裁剪是产品权限,不属于版本降级。

## 5. 意图栏:两层咨询 + 一条动作路

### 5.1 路线 A:快速回答(本地/就近 LLM)

这是 bot 的第一层、也是默认路径。它读取:

- `CockpitSnapshot` 的 metadata read-model。
- 当前页面与选中对象。
- 用户显式添加的上下文引用。

适合回答状态、计数、引用、界面解释与“去哪处理”。它不读取私域正文,不执行写操作。

UI 必须显示来源:

```text
座舱助手 · 仅快照 · 1.4s
```

### 5.2 路线 B:深入咨询(私域 profile)

当问题需要读取私域上下文、运行机械体检或进行领域判断时,由 bot 把自然语言编译成
`profile / task / scope / verbatim` 闭集参数,再调用白名单 profile。

当前闭集:

```text
项目复盘 → project-learner
团队咨询 → team-consult
```

UI 提供模式控制:

```text
[自动] [快速回答] [项目复盘] [团队咨询]
```

- `自动`:保留现有两阶段分诊。
- `快速回答`:强制只用快照,不穿透私域。
- `项目复盘` / `团队咨询`:用户显式选 profile 的人读别名,仍过同一闭集闸。
- `管理基建`:仅 founder 可见,固定映射 `infra-manager/manage`;可直接写 Infra as-code,不会由自动分诊触发。
- 快速回答可一键“深入看”;深入咨询失败可降级,但必须显式标“已降级”。

回答来源必须显示:

```text
project-learner · 私域复盘 · review · 48s
```

profile 仍然只产建议。点击“按这个做”只是进入动作草案,不会把建议直接执行。

### 5.3 创建助手

创建是 founder-only 写入口,**入口住在对象自己的页面里**,不在全局顶栏:

```text
运行页   [+ 新建工作项]
项目页   [+ 新建项目]
方式     [表单] [AI 引导]
```

- 顶栏不放全局 `+新建`。它看上去是"一个入口建所有东西",实际上只是把"建哪类对象"
  这个**已经被页面回答过**的问题,又在弹窗里问了人一遍。
- 弹窗里只剩真正正交的那一维:**怎么补 draft**。
- 表单与 AI 引导只是在**如何补 draft**上不同,最终提交路径相同。
- WorkItem 最终调用 `task_send`;默认无 backend,不创建 HermesCard/DAG。
- Project 最终调用既有 `project_upsert`;新声明默认 private。
- AI 每轮只返回 typed patch;服务端按 snapshot authority 决定下一问与受控选项,ready 后仍须人确认。
- Agent 命令面直接复用 `task_send` / `project_upsert`,不另造 UI 专用 authority。
- `oc join <slug>` 是在实际项目目录完成本机物化接入,不是声明创建;项目创建成功后把它作为明确后续步骤。

### 5.4 路线 C:动作编译

当输入表达“改变系统”时,本地 LLM 只负责编译**候选草案**,确定性代码负责校验与执行。

用户动作语义闭集:

| 动作 | 人的意图 | 典型落点 |
|---|---|---|
| 问 | 解释、诊断、比较 | 快速回答 / profile 咨询 |
| 定 | 声明目标、项目、取舍与成功标准 | area / goal / project intent |
| 派 | 找谁、跨时间或跨 Agent 执行 | A2A Task / `/work` |
| 控 | 继续、补信息、取消、改向、路由 | Task / control plane |
| 记 | 记录决定、沉淀经验 | memory / learn / runlog |

自然语言不是执行协议。任何写或运行在执行前都必须渲染结构化预览:

```text
系统理解

动作       派发异步工作
目标       完成目标层真实环境验收
归属       放大器 / one-creator
执行方     核心机
完成判据   Tier 0/1/2 返回可信结果
约束       不修改运行栈
结果类型   创建 Task

[确认运行] [修改]
```

## 6. 交互结果契约

意图栏每轮输出必须落在闭集结果,前端按类型渲染,不靠字符串猜:

```ts
type InteractionResult =
  | { type: "answer"; source: "snapshot" | "profile"; answer: string; refs: Ref[] }
  | { type: "change_draft"; command: CommandEnvelope; patch: ChangePreview }
  | { type: "task_draft"; command: CommandEnvelope; task: TaskPreview }
  | { type: "route"; command: CommandEnvelope; destination: Ref; guide: string }
  | { type: "clarify"; question: string; missing: string[] };
```

`CommandEnvelope` 是**交互协议**,不是新的业务对象真相:

```ts
interface CommandEnvelope {
  id: string;
  utterance: string;
  kind: "ask" | "declare" | "delegate" | "control" | "remember";
  context: ContextRef[];
  desired_outcome?: string;
  success?: string[];
  constraints?: string[];
  route: "direct" | "intent" | "consult" | "task" | "external";
  requires_confirmation: boolean;
}
```

`CommandEnvelope` 与权威写协议的边界:

```text
web         只展示 envelope / preview,收集确认
panel       把 LLM candidate 解析为 envelope,再确定性编译成 IntentRequest
            确认提交时重新跑 panel/src/intents.ts::accept()
private     继续按 one-creator 权威 validator 二次校验并真正写入
```

- `CommandEnvelope` 不持有 `budget / status / exposure` 等目标协议字段,也不落盘。
- `IntentRequest` 才是 area/goal/project/team/memory 的 wire format;允许集只来自 `contract/intent.ts`。
- Web 即使收到用于预览的 sanitized `IntentRequest`,也没有资格把它当已获准;每次确认都必须重新过 panel 闸。

硬规则:

1. LLM 输出是不可信输入,必须过 discriminated union schema 与目标路径自己的权威 validator。
2. `answer` 可直接返回;`change_draft` / `task_draft` 必须等人确认。
3. `route` 必须解释“为什么不能在这里做”,不能伪装成执行成功。
4. 不知道关键字段时返回 `clarify`,不得猜 slug、目标、执行方或成功判据。

## 7. 生命周期与关联

### 7.1 Command / Task / Card / Run 的边界

| 标识 | 权威 | Cockpit 的权力 |
|---|---|---|
| `command_id` | 浏览器一次临时交互 | 预览/确认;不驱动持久状态 |
| `task_id/contextId` | one-creator Brain MCP Task Store(A2A) | 只引用、投影、发受控命令 |
| `artifact_id` | A2A Task 或外部内容源 | 只展示 metadata/ref |
| `card_id` | Hermes Kanban backend 内部 Card | 仅 backend detail/evidence |
| `run_id` | backend 一次执行尝试 | 仅诊断/evidence |

Cockpit 不拥有 Task Store。持久 Task 事实、终态不变、Artifact 与 backend binding 均归
one-creator;Web/Panel 只拥有人读协议和投影。

Task 采用 A2A 生命周期:

```text
SUBMITTED → WORKING ↔ INPUT_REQUIRED/AUTH_REQUIRED
          → COMPLETED | FAILED | CANCELED | REJECTED
```

终态不可重启;重试/细化创建同 context 的新 Task。`stalled/waiting-external` 只是 OC extension
substate,不扩 A2A enum。

现行 `RunProjection` 是兼容实现:它把 Hermes ready/blocked/running Card 投成人读运行。
Task migration 完成前继续可用;迁移后改为 `TaskProjection + backend detail`,不得双份展示同一工作。

一次动作的关联目标为:

```text
command_id → task_id → artifact/record/memory refs
                    └→ optional backend refs(card/run/event)
```

关联层只存指针与投影,禁止 Panel 私建 Task/Run DB。

## 8. 创始人与合作伙伴

同一套页面按接收者重新编译,不是简单隐藏几列:

| | 创始人 | 合作伙伴 |
|---|---|---|
| 收件箱 | 全局需要介入项 | 只显示与授权 Task/项目有关的项 |
| 运行 | 全部 Task 与内部约束 | 双方承诺、当前持球者、下一步 |
| 记录 | 全部回执 | 共享决定、交付结果、证据 |
| 地图 | 全部四索引 | 只显示授权上下文;通常隐藏全局团队/基建存量 |
| 意图栏 | 可用全部获准动作 | 只能在授权 scope 内咨询、提交或回复 |

权限不是前端过滤。服务端必须按 principal/scope 构造 read-model 与动作面;前端只渲染服务端已经裁好的结果。

具体分工:

- `panel/src/` 在把 read-model / 可用动作返回浏览器**之前**按 principal/scope 裁剪。
- `web/src/` 不计算权限,也不靠隐藏按钮构成安全边界。
- panel 的裁剪只是人面早失败;真正能否调用 `team_commit`、board 写原语等仍由私域
  `brain-mcp/gate/persona.py` / surface 闸裁决。公网不能给合作伙伴扩权。

## 9. 响应式

### 宽屏(≥1280)

- 左栏 + 主区 + 可固定右侧意图栏。
- Task 详情可同时展示 Artifact/事件;Hermes backend 可展开关键路径。

### 中屏(900–1279)

- 左栏压成图标栏或顶部导航。
- 意图栏改为覆盖式 drawer,不把主区压成不可读窄列。

### 手机(<900)

- 底部导航只保留:收件箱 / 运行 / 地图。
- 记录收进运行页二级入口。
- 意图栏为全屏 bottom sheet;当前上下文 chips 固定在输入框上方。
- 收件箱仍一次一条;Task 只显示当前状态与一个主动作。

## 10. 仓库边界

### 10.1 属于 `oc-cockpit`

| 包 | 所有权 |
|---|---|
| `web/` | Shell、四页面、Intent Rail、结果渲染、响应式与可访问性 |
| `panel/` | 本地 LLM 直答/分诊、命令草案编译、调用隧道、按接收者投影、HTTP API |
| `contract/` | 人分辨率 read-model、InteractionResult、CommandEnvelope、Task/Receipt 投影契约 |
| `gateway/` | 仍只做准入与纯转发;除非新增获准路由,不承载产品逻辑 |
| `shared/` | 仅真正跨 panel/gateway 的准入/身份公共逻辑,不放业务编排 |

### 10.2 必须留在 `one-creator`

| 所有权 | 原因 |
|---|---|
| area / goal / project / team 声明与校验 | 私域业务真相 |
| A2A Task Store / policy / backend binding | 系统级工作真相与权限 |
| kanban card / run / event 状态机 | Hermes backend 内部执行真相 |
| brain-mcp 工具、persona/surface 闸 | 私域控制面 |
| dumper snapshot/adapters/whitelist | 真相源读取与出境白名单 |
| runlog / memory 正文与上浮门 | 联邦记忆真相与注入边界 |
| 新的持久 correlation 字段 | 必须随源对象保存,不能由 panel 私建第二真相 |

### 10.3 结论

**本次产品重构的前端与公网后端都应在 `oc-cockpit`。但不能承诺所有代码永远只改这个仓。**

- 页面重组、双层咨询、动作草案、现有五类 intent 的预览与提交:可全部在 `oc-cockpit` 完成。
- Task/Records 只消费 one-creator Task read-model;Hermes card/run/event 仅作兼容与 backend detail。
- 若缺持久关联、运行回执或 runlog,源头增量必须进 `one-creator`;`oc-cockpit` 只消费。

判断法只有一句:

> 这个字段是在描述 UI 怎么看/怎么操作,还是在声明世界到底发生了什么?

前者归 `oc-cockpit`,后者归其私域真相源。

## 11. 非目标

- 不自研新的 agent runtime、工作流引擎、图数据库或记忆库。
- 不把完整 DAG 变成首页视觉中心。
- 不让本地 LLM 或咨询 profile 直接执行写操作。
- 不为 Tasks/Records 在 panel 新建业务数据库。
- 不复制 one-creator 的 validator、权限规则与状态机;公网只做早失败和人读预览。
- 不把合作伙伴权限实现成纯前端隐藏。

## 12. 验收故事

设计成立至少要跑通五条故事:

1. **问:**在目标页问“这块为什么没进展”→ 快照直答 → 一键深入 project-learner → 来源清楚。
2. **定:**输入“把本季目标改为…”→ 显示字段 diff → 确认 → 权威 intent validator → 变更回执。
3. **派:**输入“让核心机完成真实验收…”→ Run 草案 → 确认 → 可追踪运行 → 中断进入收件箱。
4. **控:**从收件箱进入来源 Run → 补充信息/取消/路由 → Run 状态与消息同时收敛。
5. **记:**Run 完成 → 结果回执 → 建议沉淀一条项目记忆 → 人确认 → 留指针、不吞并正文。

详细落地阶段与文件路径见 [`PRODUCT-EXECUTION-PLAN.md`](PRODUCT-EXECUTION-PLAN.md)。