---
doc: design
title: "Project 目录工作台与 Work 收口详细设计"
status: implemented
owner: product-architecture
created: "2026-10-21"
summary: "以 Project 目录树作为唯一长期工作导航，把页面固定为概况、内容、工作，并用二级 Tab 将状态/意图、项目资料/长期文档/沉淀审核、看板/DAG/自动化映射到现有 authority。"
related:
  - ../adr/0144-project-tree-is-the-single-content-model.md
  - ../adr/0145-space-is-three-trees-and-two-lenses.md
  - project-tree-core-model-detailed-design.md
  - ../design/20-modules/work.md
  - ../design/30-interfaces/cockpit-floorplan-system-v1.md
execution_plan: project-directory-product-and-frontend-implementation-plan.md
---

# Project 目录工作台与 Work 收口详细设计

## 0. 决策摘要

Project 的产品定义固定为“目录”，不是 Goal、代码仓库或一次执行：

```text
Project
├── identity / parent / tags / lifecycle / configuration
├── child Projects
├── Content
└── Work
```

每个 Project 都使用同一组固定页面与二级视图：

```text
Project
├── 概况
│   ├── 状态
│   └── 意图
├── 内容
│   ├── 项目资料
│   ├── 长期文档
│   └── 沉淀审核
└── 工作
    ├── 看板
    ├── 执行 DAG
    └── 自动化
```

- 概况的状态只陈述目录属性与当前事实；意图是固定入口，但没有数据时明确显示空态，不创造新对象；
- 内容仍只有一套 Resource/Document/Promotion 底层能力，三个 Tab 是承重职责的产品分区，不是三套内容模型；
- 工作包含 Root Task 看板、DAG、Session、Attempt 与人工/自动推进；
- 每个 Project 保留自己的自动化文本定义与运行就绪度；外层工作台继续聚合所有项目的自动化运行配置；
- Goal、Area、Memory、Knowledge 等语义仍由 tag、普通内容和治理状态表达；
- Space 本轮保留；在最新基线已将 Notebook 归入 Space 的前提下，二级入口从 `项目 / 工作 / 团队 / 笔记 / 架构` 收敛为 `项目 / 团队 / 笔记 / 架构`；
- Automation 保持全局镜头，业务自动化的真实落点仍是 Project Work。

本轮不改变 Project、Task、Resource、Session、Attempt 的 authority；前端只重新组织已经存在的事实与动作。

## 1. 现状与问题

当前实现已经具备终局所需能力：

- Project 有 `parent` 与 `tags`，Panel 的 `buildProjects` 已生成确定性树序；
- Project 详情查询返回当前 principal 可见的完整 Project 集，可构造稳定左侧树；
- Project Resource 已接管文档、Memory、Knowledge 与 Task Context 的引用；
- Project 内已有 Root Task 看板，DAG、Session 和 Attempt 也都带 Project；
- 旧 Project 固定页为概览、Intent、Resource、Knowledge Promotion、Task。

产品层仍有四个断裂：

1. `Space / Work` 与 `Project / Task` 是同一 Work authority 的两套入口；
2. Project 列表用视觉缩进模拟树，进入详情后树消失，用户失去目录位置；
3. Resource、Promotion、Memory、Knowledge、Task records 虽已同属 Project，界面仍像多个内容系统；
4. Intent 即使与 Project tag 无关也占固定 Tab，迫使所有 Project 学习专用概念。

## 2. 核心不变量

1. Project 是树中唯一目录节点；叶子与非叶子是同一类型。
2. Parent Project 本身可拥有 Content 与 Work，不退化成不可点击的分组标题。
3. 全局 Project 树只显示 Project，不混入 Resource、Task、Session 或 Intent node。
4. Resource 树只在当前 Project 的 Content 中展示；Task DAG 只在当前 Project 的 Work 中展示。
5. 任一 Task、DAG、Session、Attempt 和业务 Schedule 必须保留 Project 身份。
6. `work` 是所有 Project 的通用能力，不是保留 tag，也不由 tag 开关。
7. tag 可以选择模板、概览区块或显式扩展入口，但不能隐式产生权限、继承、任务或自动执行。
8. 缺失数据继续显示 unknown/unavailable，不能把 `null` 渲染成 0 或空。
9. Notebook authority 与页面本轮不变；沿用最新基线已完成的 Space 单入口归位。
10. 旧 URL 只做有界兼容；所有新生成的链接必须指向 Project 内的新位置。

## 3. 信息架构

### 3.1 全局导航

```text
消息
聊天
自动化
工作台
空间
├── 项目
├── 团队
├── 笔记
└── 架构
系统
```

本轮只从 Space 删除 Work。Project、Team 不提升，Notebook 保持最新基线中的 Space 单入口，Architecture 不迁移；这些动作留给未来删除 Space 的独立决策。

该边界建立在 `origin/master@cd1b4cc3` 的 ADR 0145 与 Space 目录收敛之上。本设计进一步明确：Work 虽然复用 Project tree，
但不再占用 Space 二级入口；它只作为每个 Project 的固定页面，以及 Automation、消息、搜索等跨项目镜头的落点。

### 3.2 Project 工作台

```text
Project tree             Selected Project
┌──────────────────┬──────────────────────────────────────────┐
│ 搜索 Project     │ Parent / Project                         │
│                  │ Name · status · tags                     │
│ ▼ Parent         ├──────────────────────────────────────────┤
│   ├─ Project A   │ 概况   内容   工作                       │
│   ├─ Project B   ├──────────────────────────────────────────┤
│   ▼ Project C    │ 当前页面                                 │
│     └─ Project D │                                          │
└──────────────────┴──────────────────────────────────────────┘
```

Project tree 是 Project 工作台的稳定上下文，不随三个固定页面切换。选择另一个 Project 时尽量保留当前页面：

- 从 Content 切换 Project，进入新 Project 的 Content 根；
- 从 Work 切换 Project，进入新 Project 的 Work 看板，不携带旧 Task；
- 从扩展详情切换 Project，回到新 Project Overview；
- 搜索仅过滤树的可见路径，命中节点的祖先保留，避免项目脱离上下文。

### 3.3 Project index

未选中 Project 时，主区显示目录说明、可见 Project 数量和创建边界，左侧仍是可选择的 Project tree。
Project 创建继续由 Agent 完成；浏览器不伪造尚未存在的创建 API。

## 4. Project tree 行为

### 4.1 数据结构

前端复用最新基线中 `frontend-core/project-tree.ts` 的纯函数，从 `ProjectCard[]` 构造目录：

```ts
ProjectDirectoryNode {
  project: ProjectCard
  children: ProjectDirectoryNode[]
  depth: number
  restrictedParent: boolean
}
```

- parent 可见时挂到 parent；
- parent 不可见或不存在时成为可见根，不泄漏 parent 标题；
- 循环或重复 slug fail closed，在 UI 报告结构错误而不是递归；
- sibling 使用稳定的 `title + slug` 排序；
- 搜索匹配 title、slug、description、tags，并保留命中项全部可见祖先；
- 展开状态只属于当前浏览器页面，不写入业务 authority；Project identity 和选择仍以 URL 为准。

### 4.2 交互与可访问性

- 使用真正的 tree / treeitem 语义和层级；
- 左右键折叠/展开，上下键在可见节点间移动，Enter 打开；
- 当前 Project 使用 `aria-current="page"`，焦点与选中态分离；
- 每个展开按钮有 Project 名称和明确动作；
- 桌面 rail 始终可见并随页面滚动保持当前位置；窄屏作为独立目录抽屉，打开后捕获焦点，Escape 关闭并恢复触发按钮；
- 不用颜色单独表达 active、paused、archived；状态同时有文字或可访问名称。

## 5. 三个固定页面

### 5.1 概况

概况使用两个固定 Tab：

```text
状态 / 意图
```

状态只陈述 Project 自身：

- title、description、parent、tags、status、exposure；
- Work 状态摘要，严格区分 unknown 与 0；
- 当前已观测 instance；
- 已有 Workspace、Team、Automation 配置只能在 authority 返回时展示，不猜测默认值。

意图固定展示已有 Project Intent 图和按需正文。Project 没有 Intent graph 时显示“尚无意图节点”的权威空态。这里固定的是入口，不是新增机制；底层继续复用现有 Intent authority 与兼容路由。

### 5.2 内容

Content 使用三个并列视图：

```text
项目资料 / 长期文档 / 沉淀审核
```

项目资料承载日常项目材料：

- `notes` 与 `resources` collection 的 list/read/search；
- mkdir、upload、edit、move、trash、session-local undo；
- 文本可进入 notes 或 resources，二进制上传只进入 resources。

长期文档承载六个稳定文种：

- `product / design / adr / research / runbook / reference`；
- document policy 与 Project Git target；
- Project Resource 与 Project Git 只是保存位置，不改变文档的产品身份。

沉淀审核保留：

- Promotion list/detail；
- source refs、Task provenance、target、policy；
- approve/reject 与 applied receipt。

“沉淀审核”是治理队列，不声称 Knowledge 是另一种目录或顶层内容模型。Task Context 虽然物理上位于 Project 存储中，但生命周期属于 Work，只从执行 DAG 进入，不在内容导航中混排。

### 5.3 工作

Work 使用三个并列视图：

```text
看板 / 执行 DAG / 自动化
```

看板保留 Root-only 五列、独立分页、搜索、新建、状态推进与详情；DAG 保留依赖图、Task Context、Session、Attempt、
人工接管和返回自动控制。DAG URL 始终包含 Project，返回动作恢复同一 Project Work 看板。

自动化页不新建后端领域模型，而是组合两类既有数据：

1. 项目自己的文本定义，约定保存于 `project://<slug>/context/resources/automation.md`；
2. 现有 `ProjectAutomationPolicy`、Workspace 与 Runner readiness。

页面用“定义 → 工作区 → Runner → 执行”展示就绪链，并提供项目开关；复杂 Runner/Workspace 配置仍进入全局运行配置。全局入口负责跨项目聚合，项目页负责定义和解释本项目为何能或不能自动运行。

全局 Work surface 退役。跨 Project 的消息、自动化或搜索结果只做镜头，点击后进入真实 Project Work。

## 6. Tag 与扩展

用户可见核心概念只有 Project 与 tag。内部可以使用 provider registry 将 tag 或迁移事实映射到可选概况区块、
内容模板或详情视图，但“Extension”不是新增用户对象。

| 语义 | 核心表达 | 可选体验 |
|---|---|---|
| goal | `goal` tag +普通 Content | 成功标准、期限等概览区块 |
| area | `area` tag +普通 Content | 维护标准等概览区块 |
| intent | `intent` tag +结构化 Content/graph | 概况 / 意图与 Intent detail |
| memory | `memory` tag 或 Content collection | 搜索与追加能力，不出现 Memory 顶层页 |
| knowledge | 普通 Content + provenance/governance | 沉淀审核队列，不出现 Knowledge 容器 |

tag 不触发自动写入、权限继承、Team 安装或 Schedule。

## 7. 路由终态与兼容

### 7.1 新路由

| 页面 | Canonical route |
|---|---|
| Project index | `/?v=map&kind=projects` |
| 概况 / 状态 | `/?v=map&kind=projects&obj=project:<slug>` |
| 概况 / 意图 | `...&extension=intent&intent=<ref>` |
| 内容 / 项目资料 | `...&ptab=content` |
| 内容 / 长期文档 | `...&ptab=content&content_view=documents` |
| 内容 / 沉淀审核 | `...&ptab=content&content_view=review` |
| Work board | `...&ptab=work` |
| Work DAG | `...&ptab=work&work_view=dag&task=<id>&sel=<id>` |
| Work automation | `...&ptab=work&work_view=automation` |

### 7.2 旧路由迁移

| 旧路由 | 新路由 |
|---|---|
| `ptab=resources` | `ptab=content` |
| `ptab=knowledge` | `ptab=content&content_view=review` |
| `ptab=intent` | `extension=intent` |
| `kind=tasks&project=P` | `kind=projects&obj=project:P&ptab=work` |
| `kind=tasks&task_view=dag&project=P...` | Project Work DAG，保留 task/sel/q |
| `kind=tasks` 无 Project | Project index + `ptab=work`，选择 Project 后进入 Work |

route canonicalizer 使用 `replace`，刷新与历史返回只保留 canonical URL。兼容测试必须覆盖旧 Memory、Document、Knowledge、
global Work 和 DAG 深链。

## 8. 功能不丢失矩阵

| 现有能力 | 新位置 | 证明 |
|---|---|---|
| Project overview / parent / tags | 概况 / 状态 | authority DTO + UI contract |
| Intent index/body | 概况 / 意图 | 空态、正文按需读取、刷新恢复 |
| Resource CRUD/search | 内容 / 项目资料 | write-read、move、trash/undo |
| Document policy / Git target | 内容 / 长期文档 | CAS 与 target 状态 |
| Promotion review | 内容 / 沉淀审核 | approve/reject/applied |
| Project Root board | Work / 看板 | 五列、分页、搜索、create/mutate |
| Global board deep link | Project Work compatibility | canonical redirect |
| DAG / Task Context | Work / 执行 DAG | graph、正文、返回链 |
| Session / Attempt / takeover | Work / DAG detail | mutation receipt + refresh |
| Project automation definition/readiness | 工作 / 自动化 | Resource 文本 + 现有 readiness/policy |
| Cross-project automation | 全局运行配置 | 聚合镜头；不复制项目定义 |

## 9. 视觉设计

### 9.1 主题与对象

对象是“超级个体维护的一棵长期 Project 目录”；受众是每天在多个项目、Agent 与自动执行间切换的 Founder；
页面单一任务是：始终知道自己在哪个 Project，并在其概况、内容和工作之间无歧义切换。

### 9.2 Token

沿用 Cockpit 精密仪器语言，不另起品牌皮肤：

| 名称 | 值 | 用途 |
|---|---|---|
| Canvas | `#f3f6f8` | 工作台背景 |
| Workspace | `#f7f9fa` | 主内容底色 |
| Instrument | `#ffffff` | 目录 rail 与面板 |
| Graphite | `#18242d` | 主文字 |
| Trace | `#087985` | 当前路径与可执行动作 |
| Attention | `#9a5a00` | 阻塞和需要判断的事实 |

- Display / body：PingFang SC、Microsoft YaHei UI、Noto Sans CJK SC；
- Utility / ref：IBM Plex Mono、Cascadia Code；
- 不新增渐变、玻璃、装饰插画或新强调色；
- motion 只用于目录 rail/移动抽屉开合，并服从 reduced motion。

### 9.3 Signature

唯一视觉签名是 **Project path rail**：缩进、展开控制与当前项 Trace 标记真实编码 parent/child 和当前位置。
它来自目录模型本身，不是可替换成任意 SaaS 卡片的装饰。

采用的布局：稳定 Project tree + 安静的单 Project 工作台。

```text
DESKTOP ≥ 1024
┌ app nav ┬ project path rail ┬ project workspace ───────────┐
│ Space   │ ▼ Parent         │ Parent / Project              │
│ Project │   ├ Child A      │ [概况] [内容] [工作]          │
│ Team    │   └ Child B      │                              │
└─────────┴───────────────────┴──────────────────────────────┘

MOBILE < 768
┌ Project title       [目录] ┐
│ [概况][内容][工作]         │
│ 当前页面                   │
└────────────────────────────┘
目录按钮打开全高抽屉，选择后关闭并恢复到相同页面。
```

放弃的方案是用 Project 卡片、数字和四象限概况替代目录。它会把层级降成 Dashboard 库存，无法回答当前位置，
也会重复当前系统最需要删除的通用后台模板感。

## 10. 性能、安全与失败态

- Project detail 已有完整可见 Project 集，目录构造纯前端、O(n)，不新增 N+1；
- Project shell 分成两种有明确语义的读取：概况/意图使用 summary，Content/Work 使用 identity；identity 只读取完整可见 Project 树，
  不同步等待 Team、Infra、Intent graph 或 Work 计数，随后由当前子页面按需读取 Content 或 Task authority；
- summary 仍返回概况所需的 Work 计数与 Intent graph，不能以性能优化为由删除信息；两种读取使用不同 query key，
  避免从 Content/Work 返回概况时把轻量响应误当完整概况缓存；
- index 保留 cursor 合同并逐页补齐目录树；进入任一 Project 后使用详情组合中返回的完整可见 Project 集；
- 不可见 parent 只形成 restricted root，不显示 parent title；
- tree 搜索不请求正文；Content body、DAG、Session/Attempt 继续按需加载；
- archived/paused Project 若由 authority 返回则仍在目录中并显示文字状态；无权限或不存在的旧深链 fail closed，不猜测；
- partial source、Intent unavailable、Task column error、Promotion error 各自保持局部失败，不阻断 Project shell；
- 所有写操作继续使用现有 CAS、ETag、权限与 receipt。

## 11. 发布边界

本轮完成：

- Space 删除 Work 入口；
- Project tree 在 Project index/detail 中成为稳定导航；
- 固定页面收敛为概况 / 内容 / 工作，并在每页提供固定二级 Tab；
- Content 以项目资料 / 长期文档 / 沉淀审核映射 Resource、Document policy 与 Promotion；
- Work 合并 Project board、DAG 与项目自动化，旧 global Work 只作路由兼容；
- Intent 作为概况内固定入口，保留现有 authority 与兼容路由；
- 对应 contract、UI、system journey、文档、构建、部署和线上 smoke。

本轮不完成：删除 Space、提升 Project/Team、迁移 Architecture、迁移 Notebook、改写 Project/Task authority、
创建通用 tag rule engine、增加浏览器 Project 创建器。

## 12. 视觉完成度复核（2026-10-22）

首次收口已经完成概念和能力迁移，但真实浏览器证据显示概况仍沿用了通用 Object detail 的窄主栏：项目说明被压缩在约
350px 内，目录事实落入独立详情栏，在常见桌面宽度产生大面积无信息空白。这符合合同，却没有完成本设计“稳定目录 rail +
安静的单 Project 工作台”的视觉目标。

最终完成度修正遵循以下约束：

- Project path rail 继续作为唯一视觉签名，不增加装饰性卡片、插画或强调色；
- 概况改为全宽 Project dossier，说明、运行摘要、实例与目录信息处于同一阅读面；
- 目录信息在宽屏作为 240–288px 稳定事实栏，在窄屏回到正文末尾，保持 DOM 阅读顺序；
- 标题字号和 measure 按真实中文说明校准，避免短词大字和被迫逐行断句；
- Project index 删除与 token 约束冲突的装饰渐变；DAG 网格仍保留，因为它编码真实空间关系而不是装饰；
- Work 五列最小宽度由 190px 收敛为 144px，使 1280/1440 常用桌面宽度能同时看见完整状态集合，极窄宽度仍允许有界滚动；
- 桌面/390px 布局增加自动合同，直接断言概况使用工作区宽度、目录事实的相对位置和无横向溢出。

这次修正不改变 Project DTO、路由、Authority、写操作或三个固定页面，仅完成已经批准的信息架构的视觉表达。

## 13. 页面连续性与局部刷新合同（2026-10-22）

Project 页面采用同一条稳定性规则：导航表达位置，内容表达远端数据；数据刷新不能反向销毁位置。

```text
Application shell                 始终保留
└─ Space navigation               始终保留展开状态
   └─ Project directory rail      Project 内导航时始终保留
      └─ Project identity + tabs  切 Project / Tab 时始终保留
         └─ Floorplan canvas      只在这一层显示 loading / error / partial
```

- 只有从 URL 冷启动且尚无任何可确认 Project 数据时，才允许使用冷启动页面；
- 已经进入 Project 后，切换 Project 或概况 / 内容 / 工作必须复用最后一次成功的目录投影，新的权威读取只改变
  Floorplan canvas 状态；
- Content 内的目录/正文、Work 内的列/DAG/Task detail 继续各自拥有更细的加载边界，不提升为 Project 或应用级 Loading；
- `FloorplanFrame state="loading"` 是页面组织的统一抽象：identity、tertiary navigation、toolbar 与 evidence 的位置稳定，
  canvas 显示明确的局部状态；禁止在路由切换中从 Surface 根节点提前返回独立 Loading；
- loading 期间不得把旧项目正文伪装成新项目正文。旧数据只用于构成目录、身份和导航框架；内容区域明确显示正在读取；
- 自动合同必须人为延迟 Project identity 与 Work board 请求，并断言业务导航、目录树、当前项目、Tabs 持续可见，且不存在
  “正在组合工作面”的全页替换。
