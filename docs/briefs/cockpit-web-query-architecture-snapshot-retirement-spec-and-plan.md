# Cockpit Web 查询架构与 Snapshot 退役执行计划

> 状态：implemented
> 日期：2026-08-27
> 适用范围：`cockpit/contract`、`cockpit/panel`、`cockpit/web`、`oc_app/http_api`、
> `oc_app/modules/*/api` 与相关测试/文档
> 前置决策：Cockpit 被视为常规 Web 服务；OC App 是唯一业务后端和事实源；Panel 是 Web BFF；
> Tailscale 是私网传输与网络隔离层；OC App 继续使用单一 `:8932` 服务端口。

## 0. 执行摘要

当前系统已经完成从 Data Bus 静态同步到 Tailnet 实时 HTTP 调用的底层迁移，但 Cockpit 上层仍以
`CockpitSnapshot` 为中心：Browser 启动后请求一份全局快照，Panel 临时聚合大量 OC App 查询并缓存整包，
所有页面再从同一对象中切片消费。这不是数据副本意义上的静态同步，却延续了静态同步时期的接口、刷新、
时间戳、测试夹具和页面依赖模型。

本计划将 Cockpit 重构为常规 Web 查询架构：

1. 保留 Browser → Nginx → Panel/BFF → Tailscale sidecar → OC App `:8932` 的现有调用链。
2. 保留端到端 Account Session Bearer、OC App 权威授权、Panel 输入收窄和数据脱敏。
3. 删除全局 `/api/cockpit`、`CockpitSnapshot`、`SourceSnapshot`、整包缓存和全局轮询。
4. Browser 按页面和资源请求数据；列表、详情、组合页拥有独立 query key、加载状态和错误边界。
5. Today 使用精简的 `CockpitOverview`，只组合当前注意力所需摘要，不再承担全站库存传输。
6. WorkItem、Project、Automation、Knowledge、Desk、System 等页面使用资源级接口，正文继续按需读取。
7. Panel 只拥有人面 Experience API 和页面组合，不推导业务真相；业务状态、授权、事务、CAS、幂等和审计
   均由 OC App Module Application 负责。
8. 不引入新的 Bus、投影数据库、Redis、CQRS Read Model 服务或独立 Cockpit ACL Proxy。
9. 新旧实现可在开发分支中短暂共存以便逐页迁移，但发布终态不保留兼容端点、运行时开关或双读逻辑。

## 1. 已裁定的不变边界

### 1.1 保留的调用链

```text
Browser
  │ HTTPS
  ▼
宿主 Nginx
  ├─ /      → Cockpit Web 静态资源
  └─ /api/* → Panel :8787
                  │ Account Session Bearer
                  ▼
          tailscale-panel sidecar
          tag:cockpit-panel
                  │ Tailnet
                  ▼
             OC App :8932
                  │
                  ├─ http_api → modules/*/api → application
                  ├─ authentication / authorization
                  ├─ transaction / CAS / idempotency / audit
                  ▼
          Repository / Storage / Adapter
```

### 1.2 明确不做

- 不让 Browser 直接连接 Tailnet 或 OC App。
- 不拆分 OC App 的 Human HTTP、MCP、Runner 监听端口。
- 不恢复已经删除的私域 `cockpit/backend` 或共享 Token + `X-OC-Principal` 身份代理。
- 不把 Tailscale sidecar 变成应用层 HTTP Proxy；它继续只提供独立网络身份和路由。
- 不在 Panel 保存第二份业务数据或持久化私域正文。
- 不为了页面查询重新建立万能 `read_models` 目录。
- 不把 Agent Capability 当作 Cockpit 后端；Panel 继续调用 OC App HTTP API。
- 不在本轮引入 SSE/WebSocket。实时推送只有在普通 revalidate 无法满足明确场景时另立计划。

### 1.3 安全责任

| 层 | 权威责任 | 纵深责任 |
| --- | --- | --- |
| Nginx | TLS、同源入口、基础限流 | 不开放 Panel 容器直连公网 |
| Panel/BFF | Session Cookie 处理、CSRF、输入 schema、人面接口闭集 | 字段收窄、路径脱敏、响应大小限制 |
| Tailscale | 节点身份、Tailnet 传输、网络 ACL | `tag:cockpit-panel` 与 Gateway 身份隔离 |
| OC App | Bearer 验证、Principal、逐资源授权、事务与业务不变量 | 审计、幂等、CAS、拒绝越权查询 |

Panel 的路由闭集是减面，不是授权权威。即使请求绕过 Panel 到达 OC App，OC App 仍必须独立拒绝无权操作。

## 2. 为什么 Snapshot 应当退役

### 2.1 它已经不是快照

当前 `SourceSnapshot` 是 Panel 在请求时并发调用多个 `/v1/*` 接口得到的临时聚合结果，没有独立存储、事件
消费、checkpoint、重建流程或独立一致性 SLA。因此它既不是静态同步副本，也不是真正的 CQRS Read Model。
继续称为 Snapshot 会把“本次请求观察到的数据”误导为“某一时刻完整且一致的系统状态”。

### 2.2 它造成错误的全局依赖

当前 Shell 必须先获得一份 `CockpitSnapshot` 才能渲染页面。结果是：

- 进入任意页面都要加载与该页面无关的数据。
- 一个来源或整包请求失败可能阻断整个应用的首次渲染。
- WorkItem 详情可能先使用缓存聚合中的旧对象，再进行写入。
- Create Composer、Command Palette、Project Workspace 等功能被迫依赖整份 Snapshot。
- 任何字段变化都会扩大公共契约、Fixture 和 E2E 的修改面。

### 2.3 它隐藏了查询成本

Panel 的一次聚合会调用多个基础接口，并按 Project、Board、WorkItem 再展开查询。请求数随业务对象数量增长，
缓存只是暂时掩盖 fan-out，没有消除 N+1，也让性能和故障归因变得困难。

### 2.4 它保留了已经失真的静态同步语义

以下概念在实时 Web 架构下已经失真：

- `generated_at`：实际只是 Panel 组装完成时间。
- `generator`：当前恒为 Panel，却仍保留 dumper 来源概念。
- `refreshed_by: dumper | manual`：实时请求被错误映射成“手动”。
- “刷新快照”：真实意图应是重新验证当前页面数据。
- 固定两分钟整包轮询：来自 Bus 十分钟刷新的历史假设。
- 根据重复加载 Snapshot 在浏览器内拼出的 Trend：它不是权威历史指标。

## 3. 术语终态

### 3.1 活跃运行时允许的术语

| 术语 | 含义 |
| --- | --- |
| Resource | OC App 权威业务对象，如 WorkItem、Project、Goal、Schedule Job |
| Query | 针对列表、详情、关系或组合视图的实时读取 |
| Overview | 为 Today 页面组装的有限、非原子摘要 |
| Observation | 某个来源在本次请求中的状态和观察时间 |
| Revision | 可用于 CAS/ETag 的权威资源版本 |
| Cache | 可丢弃的性能优化，不是事实源 |

### 3.2 仍可使用 Snapshot 的场景

以下场景中的 Snapshot 保留原义，不在本次清理范围内：

- 数据库备份或恢复点。
- 不可变诊断包、审计证据或历史时点导出。
- Playwright/视觉回归的 screenshot snapshot。
- React/URL 等普通编程语境中的只读状态副本，只要不表示 Cockpit 后端整包数据。

不得机械地删除仓库内所有 `snapshot` 字符串；清理对象是“把一次普通 Web 查询当成全站快照”的运行时概念。

## 4. 目标 Web 数据架构

### 4.1 三类查询

#### A. Resource Query

直接读取单一领域的列表或详情：

```text
GET /api/work-items
GET /api/work-items/:id
GET /api/projects
GET /api/projects/:slug
GET /api/automation/jobs
GET /api/automation/jobs/:id
```

特点：独立失败、可分页、可按 revision/ETag 验证，不能依赖 Overview 才能确定资源是否存在。

#### B. Experience Query

为一个明确页面或交互组合少量领域数据：

```text
GET /api/overview
GET /api/projects/:slug/workspace
GET /api/create/options?kind=work-item
GET /api/search?q=...
GET /api/system/status
```

Experience Query 属于 Panel/BFF；它可以重排、命名和裁剪数据，但不得发明业务状态。

#### C. On-demand Body Query

只有用户显式打开时才读取正文或大对象：

```text
GET /api/notebook/read?ref=...
GET /api/memory/read?ref=...
GET /api/desk/read?path=...
GET /api/work-plans/:board/subgraph?root=...
GET /api/automation/runs/:id/output
```

正文、大型图、日志和执行输出不得进入 Overview 或列表响应。

### 4.2 Today Overview

`GET /api/overview` 是唯一允许跨多个领域进行首屏组合的接口。它回答“现在需要我关注什么”，而不是“系统里
有什么”。建议契约：

```ts
interface CockpitOverview {
  assembled_at: string;
  focus: FocusSummary | null;
  attention: AttentionItem[];
  active_work: ActiveWorkSummary[];
  exceptions: SystemExceptionSummary[];
  sections: {
    focus: SectionObservation;
    attention: SectionObservation;
    active_work: SectionObservation;
    system: SectionObservation;
  };
}

interface SectionObservation {
  state: "ok" | "empty" | "partial" | "unavailable";
  observed_at: string;
  detail?: string;
}
```

约束：

- Overview 不包含全部 Project、Goal、Team、Infra、Memory、Notebook、Desk、Cron 库存。
- Overview 不包含正文、完整 Card Graph、完整 Ledger、日志或运行输出。
- `assembled_at` 只描述本次组合时间，不暗示跨来源原子一致性。
- 每个 section 可独立 `partial/unavailable`；某节失败不影响其他节返回。
- Overview 的上游请求数必须为 O(领域数)，不能随 Project/Board/WorkItem 数量线性增长。

### 4.3 资源响应规范

列表响应统一为：

```ts
interface Page<T> {
  items: T[];
  next_cursor: string | null;
  observed_at: string;
}
```

详情响应必须包含权威 revision：

```ts
interface ResourceResponse<T> {
  item: T;
  revision: number | string;
  observed_at: string;
}
```

错误响应统一为：

```ts
interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    detail?: unknown;
    request_id?: string;
  };
}
```

HTTP 状态语义：

| 状态 | 含义 |
| --- | --- |
| 400 | HTTP 输入形状错误 |
| 401 | 未认证或 Session 失效 |
| 403 | 已认证但无权执行；只有不存在性保护需要时才返回 404 |
| 404 | 资源不存在或按安全策略不可见 |
| 409 | revision/CAS 冲突或幂等冲突 |
| 422 | 领域规则拒绝 |
| 502/503/504 | Panel 到 OC App 的上游或网络故障 |

## 5. 页面到查询的映射

| 页面/交互 | 首次查询 | 后续按需查询 | 不再依赖 |
| --- | --- | --- | --- |
| Shell | `/api/me` | 无 | `/api/cockpit` |
| 今日 | `/api/overview`、个人 triage | Attention 动作相关详情 | 全站库存 |
| 发起 | 页面本身无数据 | `/api/create/options?kind=...` | Project/Team/Infra 整包 |
| 工作列表 | `/api/work-items?status=...&cursor=...` | 翻页/筛选 | Snapshot WorkItems |
| WorkItem 详情 | `/api/work-items/:id` | plan、graph、artifact、ledger | Snapshot 中旧对象 |
| 空间 | `/api/space/overview` 或领域列表 | Project/Goal/Team/Infra 详情 | 全部对象一次加载 |
| Project Workspace | `/api/projects/:slug/workspace` | WorkItems、Knowledge、Activity 分页 | 全站 join |
| 自动化 | `/api/automation/jobs` | job、runs、output | Snapshot Cron 列表 |
| 知识 | `/api/knowledge/notebook`、`/api/knowledge/memory` | 单篇正文 | Snapshot 索引 |
| 文件 | `/api/desk?path=...` | stat/read/write/move | Snapshot Desk 浅索引 |
| 系统与设置 | `/api/system/status` | storage、hands、connections | Snapshot sources/infra |
| Command Palette | 输入后 `/api/search?q=...` | 选中后资源详情 | 全 Snapshot 本地索引 |

页面可以并行查询彼此独立的数据，但不能为了减少 HTTP 数量重新组合成全局对象。

## 6. OC App 责任与改造

### 6.1 应补齐的查询能力

Panel 当前 fan-out 暴露出 OC App HTTP Query 粒度不足。实施前先逐页盘点，优先补齐：

- WorkItem 可分页列表、权威详情及 execution summary。
- WorkItem 与 WorkPlan/Execution 的批量摘要，避免每个 Board 三次查询。
- 批量 Subgraph 或明确的单 WorkItem Plan 查询，避免 Overview 为全部 WorkItem 拉图。
- Project 列表、详情和 Project Workspace 所需的稳定业务关系。
- Area、Goal、Team、Infra 的列表/详情查询。
- Schedule Job 列表和详情；Run/Output 保持按需。
- Notebook、Memory、Desk 的分页/目录查询，正文继续按需。
- 可搜索的有界对象索引，或按 query 跨已授权资源搜索。
- System Status 所需的连接、存储与来源健康查询。

### 6.2 业务语义归属

以下推导不得继续只存在于 Panel：

- WorkItem 的 `execution_state`。
- 执行步骤总数、完成数、阻塞数和是否完整。
- 当前 Role/Hand 持有者。
- 是否处于 awaiting acceptance。
- 权威 exception 类型和数量。
- 资源可见性和项目归属。

如果这些语义是 WorkItem/Execution 的稳定业务语言，应由相应 Module Application 查询返回。Panel 只把它们
投影成 Today 卡片或页面文案。

### 6.3 不建立万能聚合模块

只有某个跨域概念拥有独立生命周期、业务规则和多个消费者时，才新增业务模块。例如 Attention 若未来同时被
Cockpit、通知系统和 Agent 使用，并形成稳定的确认/稍后/恢复生命周期，可以成为独立模块。仅为 Today 排版而
做的组合继续留在 Panel。

## 7. Panel/BFF 责任与改造

### 7.1 新接口组织

Panel 应按资源和体验能力拆分路由与 controller，避免继续把所有逻辑堆在 `server.ts`：

```text
cockpit/panel/src/
├── server.ts                 # process、session、顶层 dispatch
├── api/
│   ├── overview.ts
│   ├── work-items.ts
│   ├── projects.ts
│   ├── space.ts
│   ├── automation.ts
│   ├── knowledge.ts
│   ├── desk.ts
│   ├── system.ts
│   ├── search.ts
│   └── create-options.ts
├── upstream/
│   ├── client.ts             # OC App HTTP、timeout、error translation
│   └── contracts.ts
├── presentation/
│   ├── overview.ts           # UI 组合，不含业务规则
│   └── redaction.ts
└── session/...
```

目录名可按现有工程风格微调，但职责边界必须保持。

### 7.2 缓存规则

- 删除 `snapshotCache`、`SNAPSHOT_TTL_MS` 和 `invalidateSnapshot`。
- Browser Query Cache 是主要交互缓存。
- Panel 初始实现不缓存业务响应，只允许同一时刻的 identical GET request coalescing。
- 如果生产测量证明 Overview 需要服务端缓存，可增加不超过 15 秒、按 Principal + query 参数分桶的内存缓存，
  并返回明确 `Age`/`observed_at`；不得落盘或成为离线兜底。
- 上游不可达时不得静默返回旧数据。若 Browser 保留上一次结果，UI 必须明确显示重新验证失败和旧数据时间。

### 7.3 数据收窄

- Panel 仅返回页面所需字段；默认不透传 OC App 原始对象的未知字段。
- 路径、凭据、内部主机名和正文继续执行构造式白名单及脱敏。
- 列表必须有页大小上限；搜索必须有最小 query 长度、最大结果数和超时。
- Project Workspace/Overview 等组合接口必须为每个 section 设置独立超时和状态，不无限等待最慢来源。

## 8. Web 前端责任与改造

### 8.1 Query 基础设施

Web 使用 `@tanstack/react-query` 作为资源查询、缓存、失效和重新验证机制，不继续扩展自制的全局
`useSnapshot` 状态机。建立：

```text
cockpit/web/src/query/
├── client.ts
├── keys.ts
├── overview.ts
├── work-items.ts
├── projects.ts
├── automation.ts
├── knowledge.ts
├── desk.ts
├── system.ts
└── search.ts
```

统一 query key 示例：

```ts
queryKeys.overview(principalId)
queryKeys.workItems({ status, project, cursor })
queryKeys.workItem(id)
queryKeys.projectWorkspace(slug)
queryKeys.automationJobs(filters)
queryKeys.systemStatus()
```

### 8.2 默认重新验证策略

- Overview：进入 Today 时加载；窗口聚焦和网络恢复时 revalidate；60 秒 stale time。
- 列表：路由进入和筛选变化时加载；30 秒 stale time；保留上一页数据只用于翻页过渡。
- 详情：打开时直接读取权威详情；写操作前不得只依赖列表对象；15 秒 stale time。
- System Status：进入页面时加载；页面可见时 30–60 秒轮询。
- Agent Run 等真实运行态：保留现有按运行需要的观察机制，不归入 Overview 轮询。
- 正文/大型图：按需加载；关闭抽屉后可短期缓存，但不主动轮询。

具体时间可以依据生产数据调整，但不得恢复“无论当前页面是什么都轮询全站”的行为。

### 8.3 Shell 终态

Shell 只依赖登录信息、导航和本地 UI 状态：

```text
App bootstrap → /api/me → render Shell
                        → 当前 route 自己加载数据
```

删除全屏 Snapshot loading/error gate。某个页面加载失败只显示该页面或 section 的错误状态，左栏、顶栏、登出和
其他页面仍然可用。

### 8.4 写后失效

Mutation 成功后按资源关系精确 invalidation：

| 写操作 | 失效 Query |
| --- | --- |
| 创建 WorkItem | WorkItem 列表、Overview、所属 Project Workspace |
| 更新/验收/取消 WorkItem | WorkItem 详情、相关列表、Overview、Project Workspace |
| Board/Card 动作 | WorkItem 详情中的 execution/plan、Overview；必要时 Board Query |
| 创建 Project | Project 列表、Space、Create Options |
| Triage Done/Snooze | 当前用户 Overview、Triage |
| Schedule 控制 | Job 详情、Job 列表、System Status（若相关） |
| Desk/Notebook/Memory 写入 | 对应目录/索引和当前资源详情 |

不得再用“清空整份 Snapshot”代替依赖关系。

### 8.5 搜索和创建器解耦

- Command Palette 改为服务端有界搜索，不能依赖全站对象已经在浏览器内存中。
- Create Composer 打开后请求 `create/options`，只返回当前创建类型需要的 Project、Area、Goal、Role、Hand
  选择项。
- 默认值只能来自显式 options response 或用户偏好，不能从全局 Snapshot 的“第一个对象”隐式猜测。

### 8.6 Trend 处理

删除基于重复 Snapshot 轮询在浏览器内临时累积的 `useTrend`。如果产品确实需要“变好还是变坏”，必须由
拥有时间序列事实的后端接口提供稳定采样、窗口和口径；另立指标方案，不在本轮伪造历史。

## 9. 失败、空态与新鲜度

### 9.1 三种状态不能混淆

- `empty`：权威接口成功，确认当前没有项目。
- `unavailable`：接口、依赖或网络不可达，无法判断有没有项目。
- `error`：请求或数据违反契约，不能安全显示。

普通资源接口用 HTTP 状态表达失败；只有 Overview/Workspace 这类组合查询才在 200 响应中携带 section-level
`partial/unavailable`。

### 9.2 Browser 保留旧数据时的规则

React Query 可以在重新验证失败时保留上次成功结果，但 UI 必须同时显示：

- 上次成功的 `observed_at`。
- 本次 revalidate 失败。
- 可重试动作。

旧数据不能看起来与新数据完全相同，也不能被用于高风险写入的 revision。

### 9.3 System Status

系统页要区分：

- Panel 自身是否可用。
- Tailnet/OC App 是否可达。
- 当前请求是否通过认证。
- 各业务来源最近一次观察状态。
- Storage/备份等业务健康收据的自身生成时间。

`StorageHealth.generated_at` 等真实领域字段可以保留；不能因为删除 Cockpit Snapshot 就机械改名。

## 10. 契约与类型归属

### 10.1 Panel ↔ Web

`cockpit/contract` 只保留 Panel 对 Web 的公开 Experience/Resource DTO。按域拆分：

```text
contract/
├── common.ts
├── overview.ts
├── work-item.ts
├── project.ts
├── space.ts
├── automation.ts
├── knowledge.ts
├── desk.ts
├── system.ts
└── errors.ts
```

删除把全部域重新装进一个根接口的 `cockpit.ts`。可以保留各领域已有类型，但不得再汇总成
`CockpitSnapshot`。

### 10.2 Panel ↔ OC App

- OC App HTTP DTO 继续是 consumer-neutral 合同。
- Panel 在 upstream 边界执行运行时形状校验；不能把未知 JSON 直接断言为 UI 类型。
- 优先以 OC App HTTP/OpenAPI 或生成 schema 固化 Python/TypeScript 边界；若本轮不引入生成器，至少以
  contract test 锁定必要字段、错误状态和权限行为。
- Panel ViewModel 不进入 `oc_app/modules/*/api`。

## 11. 退役清单

### 11.1 Contract

- 删除 `CockpitSnapshot`。
- 删除仅为整包组装存在的 `SourceSnapshot` 与 `SourceStatus` 根结构。
- 把仍然有效的领域投影类型迁入对应 contract 文件。
- 删除 `generated_at`、`generator`、`refreshed_by` 的 Cockpit 根语义。
- 更新 semantic catalog 中 `concept.cockpit.snapshot` 等活跃描述。

### 11.2 Panel

- 删除 `GET /api/cockpit`。
- 删除 `loadCockpit`、`snapshotCache`、`SNAPSHOT_TTL_MS`、`invalidateSnapshot`。
- 删除 `panel/src/snapshot/assemble.ts`、`boards.ts`、`team.ts`，或将仍有价值的纯 UI 组合迁入明确的
  `presentation/overview.ts`。
- 拆解万能 `project.ts`；业务推导下沉 OC App，脱敏保留为独立模块。
- 删除 `snapshot-contract.ts` 和 `snapshot:check`，替换为 endpoint contract tests。
- 清理 `Cockpit Backend`、dumper、Bus、手动刷新等过期注释。

### 11.3 Web

- 删除 `useSnapshot.ts`、`fetchCockpit()` 和 Shell 的全局 Snapshot gate。
- 将巨型 `fixture.ts` 拆成 endpoint-scoped fixtures/mocks。
- 删除 `useTrend` 的 Snapshot 历史实现。
- 将所有组件的 `snapshot: CockpitSnapshot` props 改为页面 DTO 或专用 query hook。
- Command Palette、Create Composer、Project Workspace 改用独立查询。
- SystemStatus 删除 `dumper/manual` 展示，改为连接状态和 section observation。
- 删除全站两分钟轮询与“刷新快照”文案。

### 11.4 Tests

- 删除以 `/api/cockpit` 为断言入口的 E2E。
- 使用每个 endpoint 的授权、空态、错误态和契约测试。
- E2E mock 按请求路径返回数据，不能用一份全量对象伪装生产事实。
- 保留视觉 screenshot snapshot；其名称不属于本次语义清理。
- 增加负向断言：进入 WorkItem 页面不得请求 Team/Infra/Notebook 等无关接口。

### 11.5 Docs

- 更新 `cockpit/docs/COCKPIT-REFACTOR-IMPLEMENTATION-PLAN.md` 中把 Snapshot 当终态的章节和验证矩阵。
- 更新 `docs/briefs/oc-app-two-surfaces-one-application-api-plan.md` §6，将“Cockpit Snapshot”改为
  “Cockpit Experience Queries”，并引用本文。
- 将 `cockpit/docs/DESIGN.md`、`cockpit/PLAN.md`、旧 Frontend v2 设计中的 Bus/Snapshot 方案标为历史或
  superseded，不继续作为实现权威。
- 新增/更新 ADR，记录 Snapshot 退役、Web Query 终态及不引入 Read Model Store 的决定。

## 12. 实施工作包

### WP0 — 基线与依赖图

- [ ] 记录当前 `/api/cockpit` payload 大小、Panel 上游请求数和关键页面首次可用时间。
- [ ] 生成 `CockpitSnapshot` 字段 → 消费组件 → 权威 OC App 来源的迁移台账。
- [ ] 标记哪些字段属于业务语义、UI 投影、健康观察或历史死字段。
- [ ] 固化当前认证、成员/伙伴隔离、CAS、审计和浏览器主旅程测试。
- [ ] 冻结 Snapshot 新增字段；迁移期间不得继续扩大旧契约。

退出条件：每个 Snapshot 字段都有“迁入新接口/删除/另立历史指标”三种明确归宿之一。

### WP1 — OC App Query 补齐与 N+1 消除

- [ ] 为 WorkItem、Project、Area、Goal、Team、Infra、Schedule 补齐所需列表/详情查询。
- [ ] 将 WorkItem execution summary 等业务推导迁入 Module Application 查询。
- [ ] 为 WorkPlan/Execution 提供批量或 WorkItem-scoped 查询，消除按 Board/WorkItem fan-out。
- [ ] 为列表增加分页、筛选和稳定排序。
- [ ] 为详情返回 revision，并锁定 401/403/404/409/422 行为。
- [ ] 增加跨 Principal、跨 Project 不可见性和不存在性 oracle 测试。

退出条件：Panel 构建任一目标页面时不需要遍历对象逐个查询，且不再推导权威业务状态。

### WP2 — Panel Resource/Experience API

- [ ] 建立统一 upstream client、timeout、错误翻译和 request correlation。
- [ ] 实现 `/api/overview`。
- [ ] 实现 WorkItem、Project、Space、Automation、Knowledge、Desk、System、Search、Create Options 接口。
- [ ] 为 Overview/Workspace 实现 section-level fail-soft。
- [ ] 为所有响应执行构造式字段白名单和路径脱敏。
- [ ] 添加 endpoint contract、权限、超时、部分失败和 payload 上限测试。

退出条件：新 Panel API 可独立服务所有页面，不要求 `/api/cockpit` 作为前置请求。

### WP3 — Web Query 基础设施与 Shell 解耦

- [ ] 引入 React Query，建立 QueryClient、query keys、统一错误和 revalidate 策略。
- [ ] Shell 只依赖 `/api/me`，删除 Snapshot 首屏 gate。
- [ ] 建立页面级 skeleton、empty、partial、unavailable、error 组件。
- [ ] 建立 endpoint-scoped dev fixture/mock 机制。
- [ ] 增加网络测试，证明进入一个路由不会请求无关领域。

退出条件：即使 Overview 或任一业务来源故障，用户仍可进入 Shell 和其他独立页面。

### WP4 — 页面逐批迁移

迁移顺序固定如下，先把对一致性要求最高的资源从旧整包中拆出：

1. WorkItem 列表和详情。
2. WorkPlan/Card/Run 下钻。
3. Automation 列表和详情。
4. Knowledge 与 Desk。
5. Space、Project Workspace、Team、Infra。
6. Command Palette 与 Create Composer。
7. Today Overview 与 System Status。

每迁移一个页面：

- [ ] 替换 `snapshot` prop 和本地过滤。
- [ ] 接入独立 query hook。
- [ ] 接入写后精确 invalidation。
- [ ] 覆盖 loading/empty/partial/unavailable/error。
- [ ] 添加实际网络请求断言。
- [ ] 从 Snapshot 字段台账移除对应字段。

退出条件：Web 已无可见页面读取 `CockpitSnapshot`，旧接口只剩待删除代码而无消费者。

### WP5 — Snapshot Fresh Cut

- [ ] 删除 Web 的 `useSnapshot`、全量 fixture、Trend 和相关类型。
- [ ] 删除 Panel `/api/cockpit`、组装器、整包缓存和失效逻辑。
- [ ] 删除 Contract 根 Snapshot 类型和 source 根结构。
- [ ] 删除 `/api/cockpit` E2E、Smoke 和旧 mock。
- [ ] 清理生成/刷新/dumper/manual/Bus 文案与 active docs。
- [ ] 全仓搜索并逐项审计剩余 `snapshot`，只保留 §3.2 的合法语义。

退出条件：生产构建中不存在 `/api/cockpit`、`CockpitSnapshot`、`SourceSnapshot` 或全局 Snapshot 轮询。

### WP6 — 终态验证与发布

- [ ] 执行 Web lint/build、Panel build/contract、OC App domain/application/http tests。
- [ ] 执行 Founder、Member、Partner 三类身份 E2E。
- [ ] 故障注入：OC App 不可达、单领域失败、超时、Session 失效、CAS 冲突。
- [ ] 检查 Today、WorkItem、Project、Automation、Knowledge、Desk、System 的真实网络请求。
- [ ] 记录 payload、请求数、p95 和首屏交互时间，与 WP0 基线对比。
- [ ] 同一发布单元部署 OC App → Panel → Web；不发布旧/new 双协议终态。
- [ ] 准备代码版本回滚，不以保留旧运行时兼容层作为回滚方案。

退出条件：所有完成标准通过，旧 Snapshot 路径被物理删除，文档和运行时一致。

## 13. 测试与验收矩阵

| 目标 | 必须证据 |
| --- | --- |
| Shell 不依赖全站数据 | `/api/me` 成功、Overview 503 时仍能导航 |
| 路由按需取数 | Playwright 断言 WorkItem 页不请求 Team/Infra/Knowledge |
| 详情权威新鲜 | 直接 GET detail，写入携带该响应 revision |
| 写后精确刷新 | mutation 后只 invalidation 相关 query keys |
| Overview fail-soft | 单 section 失败仍 200，状态/时间/原因明确 |
| 空与不可用不混淆 | endpoint contract + UI 文案双重断言 |
| 无跨用户泄漏 | Founder/Member/Partner 列表、详情、搜索、options 负向测试 |
| 无 N+1 | 请求计数不随 Project/Board/WorkItem 数量线性增长 |
| 无第二真相源 | Panel 无持久化业务数据、无离线旧数据 fallback |
| 无历史语义残留 | active runtime 无 dumper/manual/Bus refresh 语义 |
| 安全链路保持 | Browser 不直连 OC App；Panel 只发真实 Account Bearer |

## 14. 性能与可观测性门槛

### 14.1 性能门槛

- Shell 静态框架不等待任何领域数据。
- Today 首次加载只发一个 Browser → Panel Overview 请求。
- WorkItem 列表只发一个列表请求；详情最多再发一个详情请求，大图/正文按用户动作加载。
- Overview 上游请求数不得随对象数量增长。
- 默认列表页大小不超过 50；大图、日志和正文均设置显式 budget。
- Overview JSON 目标不超过 80 KiB；超过时必须通过字段审计，而不是提高上限了事。

### 14.2 可观测性

Panel 对每个请求记录：

- request id、principal id 的不可逆/安全表示、路由、状态码、耗时。
- 上游 OC App 调用数、每个调用耗时和失败类别。
- Overview section 状态和超时，不记录正文或敏感 payload。

OC App 继续记录权威授权结果、命令审计、幂等和领域拒绝。Panel 不重复生成第二份业务审计事实。

## 15. 发布与回滚

### 15.1 发布策略

本次是受控 Fresh Cut：

1. 开发分支内先加 OC App 查询和新 Panel 接口。
2. Web 逐页切换；旧 Snapshot 只作为未迁移页面的临时编译依赖。
3. 所有页面迁移后，在同一变更集中删除旧路径。
4. 先部署向后兼容的新 OC App，再部署已无 Snapshot 的 Panel 和 Web。
5. 验收后确认生产网络中不再出现 `/api/cockpit` 请求。

开发过程中的临时共存不是产品兼容承诺，不增加 feature flag、版本协商或长期双读。

### 15.2 回滚策略

- 回滚单位是上一个完整可部署版本。
- 不保留 Bus、静态 JSON 或旧 Snapshot endpoint 作为常驻逃生通道。
- 数据 schema 变更若不可逆，必须在对应 OC App 工作包中单独提供备份/恢复步骤；本计划本身不要求业务数据迁移。

## 16. 完成定义

只有同时满足以下条件，Snapshot 退役才算完成：

1. Browser 启动不请求 `/api/cockpit`，Shell 不持有全局业务对象。
2. 每个页面只加载自身所需资源，列表与详情拥有独立错误和加载边界。
3. WorkItem 等写操作使用实时详情 revision，并精确失效相关查询。
4. Today 仅消费有限 Overview；Overview 不包含全站库存、正文或完整执行图。
5. Panel 不再维护整包缓存，也不在上游失败时返回旧业务副本。
6. OC App 返回权威业务状态；Panel 不通过拼接 Board/Card 猜测 WorkItem 真相。
7. 请求数量不随 Project/Board/WorkItem 数量形成 N+1。
8. Founder/Member/Partner 授权、不可见性与不存在性保护全部通过。
9. 旧 Contract、Panel 组装器、Web hooks、Fixture、E2E 和活跃文档已删除或改写。
10. 保留的 Snapshot 词汇都符合 §3.2，不再表示普通 Cockpit 页面 GET。
11. Browser → Panel → 独立 Tailscale sidecar → 单端口 OC App 的安全调用链保持不变。
12. 没有新增 Bus、投影数据库、独立 Read Model 服务或 ACL Proxy。

## 17. 决策日志

- 2026-08-27：将 Cockpit 视为常规 Web 服务，Tailscale 只作为网络传输层。
- 2026-08-27：保留 Panel/BFF，不将其误判为应退役的兼容层。
- 2026-08-27：不恢复旧私域 Cockpit Backend；身份使用端到端 Account Session Bearer。
- 2026-08-27：保留独立 `tailscale-panel` sidecar 和 `tag:cockpit-panel` 网络身份。
- 2026-08-27：OC App 继续使用单端口 `:8932`，不按 Human/MCP/Runner 拆端口。
- 2026-08-27：删除全局 Cockpit Snapshot，Today 仅保留有限 Overview。
- 2026-08-27：不为当前实时查询虚构 CQRS Read Model；未来只有在出现独立 store、consumer、checkpoint、
  rebuild 和一致性 SLA 后再重新评估。
- 2026-08-27：最终发布不保留 `/api/cockpit` 兼容端点或双读逻辑。

## 18. 实施收据

2026-08-27 已按 Fresh Cut 完成，最终实现以本节和运行时代码为准：

- Browser 仅按路由使用 TanStack Query 请求 `/api/overview`、`/api/work`、`/api/space`、
  `/api/automation`、`/api/knowledge`、`/api/desk`、`/api/system/status` 与资源详情。
- Panel 的每条页面路由声明自己的 `ExperienceResource` 闭集，逐请求读取 OC App；无跨请求业务缓存、
  无全域 `ExperienceProjection` 中间层、无离线旧数据回退。
- `/api/run?board=&card=` 只在打开 Run 时读取单个执行子图；Work 列表不为每张卡预取子图。
- Today 的 pending 读取为一次有界批量查询；WorkPlan 使用 boards batch，避免对象级 N+1。
- `CockpitSnapshot`、`SourceSnapshot`、`useSnapshot`、`snapshotCache`、生产 fixture、Trend 拼接和
  `/api/cockpit` 已物理删除；该旧路径仅在负向回归测试中断言 404。
- Project portfolio 体检不再复用 Cockpit Snapshot 名义；它通过 OC App application query 按需读取
  `runtime facts`，降级开关为 `--no-runtime-facts`。
- 浏览器到 OC App 继续透传 Account Session Bearer；Panel 只做输入闭集和构造式响应裁剪，OC App
  继续承担权威 ACL、业务校验、CAS、幂等和审计。
- 生产调用链保持 Browser → Nginx → Panel → `tailscale-panel` → OC App `:8932`；没有新增端口、
  数据总线、投影库、第二 ACL 服务或长期兼容开关。

原工作包中的路径和接口名是实施前的约束性示例；实际端点采用仓内既有命名风格。未建立产品兼容别名。
