# Cockpit 人类控制面重构实施计划

状态：已完成（2026-08-27）

基线：`master@d8670eb1`
产品目标：把 Cockpit 从 OC 模块目录重构为人的注意力、委派、跟踪、验收与沉淀控制面。

## 1. 完成定义

重构完成必须同时满足以下条件，任何单项页面截图或 Fixture 测试通过都不能替代它们：

1. 人能够沿着“今日 → 发起 → 工作 → 验收 → 沉淀”完成一条真实工作闭环。
2. 一级导航按人的任务组织，而不是平铺 OC 内部模块。
3. WorkItem 是业务完成权威；Card、DAG、Run 只作为执行下钻。
4. 所有可见页面都连接真实数据源，或明确显示 `empty / partial / unavailable / error`，不以空数组伪装不可用。
5. WorkItem 创建、更新、验收、取消均有带并发修订检查的 HTTP 与 Panel 写路径。
6. 待人处理项必须有真实动作或稳定 Deep Link，“复制引用”不得作为默认主动作。
7. 常用路径在桌面和移动端均可操作；键盘、焦点和颜色语义满足基本无障碍要求。
8. 契约、单元、E2E、真实运行浏览器四层证据全部通过。

## 2. 目标信息架构

### 一级入口

| 入口 | 回答的问题 | 主要对象 |
| --- | --- | --- |
| 今日 | 现在最需要我做什么？ | Attention、HITL、Acceptance、Exception |
| 发起 | 我想让系统完成什么？ | Intent、Agent Run、WorkItem、Project |
| 工作 | 我委派的事进展和结果如何？ | WorkItem、WorkPlan、Card、Execution |
| 空间 | 这些工作属于什么方向和资源？ | Area、Goal、Project、Team、Infra |
| 自动化 | 哪些事情在自动运行，哪里失败？ | Schedule、Run、Activity |
| 知识 | 已知结论与人的笔记在哪里？ | Memory、Notebook、Receipt |
| 文件 | 工作文件在哪里？ | Desk |
| 系统与设置 | 数据源、连接与存储是否健康？ | Source health、Hands、Storage |

移动端固定入口为“今日 / 发起 / 工作 / 空间”，其余入口收进更多菜单。

## 3. 实施工作包

### WP0 — 基线、契约与证据

- [x] 固化当前构建、测试和浏览器运行命令。
- [x] 为 Snapshot Section 定义可用性语义和来源时间。
- [x] 增加生产组装测试，覆盖成功、空、部分失败和全失败。
- [x] 记录 Fixture 只承担视觉/交互回归，不能证明生产数据可用。

退出条件：测试能在字段被硬编码为空、接口未调用或不可用被伪装为空时失败。

### WP1 — 恢复生产事实链路

- [x] 盘点当前 HTTP Query/Command 覆盖与 Snapshot 消费字段。
- [x] 接入 Schedule、Desk、Notebook/Memory、Project Intent 等已有 HTTP 能力。
- [x] 对暂时没有列表 Query 的模块返回显式不可用状态，不制造假数据。
- [x] 从 Board 投影回填 WorkItem 执行摘要、当前持有者和异常。
- [x] 保持 Snapshot metadata-only；正文继续按需读取。

退出条件：每个可见二级页面都能解释自己的数据来源和当前可用状态。

### WP2 — WorkItem 人类控制闭环

- [x] 在 Human REST contract 暴露 update / accept / cancel。
- [x] 保留 `expected_revision` CAS 和领域校验，不做前端乐观造真。
- [x] 在 Panel 增加受认证的同源代理和输入白名单。
- [x] 在 Web API 增加类型化客户端。
- [x] WorkItem 详情提供“更新 / 接受 / 要求修改 / 取消”的清晰动作。
- [x] 成功后刷新 Snapshot，并显示 Receipt/Audit 状态。

退出条件：真实 WorkItem 能从创建走到验收或取消，冲突和不满足验收条件均诚实显示。

### WP3 — Shell 与导航重构

- [x] 一级导航改为目标信息架构，保留旧 URL 兼容映射。
- [x] Top Bar 简化为当前 Focus、全局搜索、发起和系统状态。
- [x] 路由页面按需加载，关系图/DAG 依赖仅在打开时加载。
- [x] 清理“右侧对话栏”、Backlog 等过期人类文案。
- [x] 建立统一 PageHeader、SectionState、ObjectLink、ActionBar。

退出条件：用户无需理解 OC 模块名即可在四个核心入口间完成导航。

### WP4 — 今日与发起

- [x] 今日分为“待你处理 / 正在推进 / 系统摘要”。
- [x] Attention 卡明确 why now、影响、建议动作、证据和更新时间。
- [x] 保留专注队列模式，但将 Done/Snooze 迁移为按用户持久化事实。
- [x] 发起页以自然语言意图为主，快捷项为辅。
- [x] 发起前显示目标、归属、完成标准、上下文与权限提案。

退出条件：首次进入 10 秒内可识别最高优先事项，发起工作无需先选择内部 Flow 名称。

### WP5 — 工作与验收中心

- [x] 默认视图收敛为“进行中 / 等我处理 / 已完成”。
- [x] WorkItem 行优先展示结果、持有者、障碍和下一步。
- [x] 详情重组为概览、计划、执行、产物、决策五个区块。
- [x] Card/Run 从一级入口下沉为 WorkItem 执行详情。
- [x] 验收动作同时展示 criteria、artifact、root card 与 ledger gate。

退出条件：业务状态和执行状态不再混淆，用户能在一个详情页完成验收判断。

### WP6 — 空间、知识与系统整合

- [x] 空间聚合 Goal、Project、Team、Infra，并以搜索和对象关系为主。
- [x] Project 成为目标、工作、知识、资源和活动的长期 Hub。
- [x] Memory 与 Notebook 合并为“知识”，保留来源标签与只读边界。
- [x] Desk 对外命名为“文件”。
- [x] Storage health、Hands、Onboarding 归入“系统与设置”。

退出条件：低频诊断能力仍可达，但不与人的日常闭环争夺一级注意力。

### WP7 — 质量、性能与浏览器验收

- [x] TypeScript、Python 合约测试和构建通过。
- [x] 添加核心旅程 E2E：处理 Attention、发起 WorkItem、跟踪与验收、自动化失败处理。
- [x] 覆盖 1440、1024、768、390 宽度。
- [x] 检查键盘导航、焦点圈、触控目标和非颜色状态表达。
- [x] 检查首屏 Chunk；Cytoscape 等重依赖不得阻塞 Today。
- [x] 启动实际服务，通过浏览器完成桌面和移动视口验收并保存截图/trace。

退出条件：真实服务旅程通过；离线视觉回归、生产契约和浏览器证据三者一致。

## 4. 变更策略

- 小步提交形状但不创建未经请求的 Git commit；每个工作包都保持可构建。
- 先增加新契约和兼容映射，再删除旧入口，避免一次性切断 Deep Link。
- 不迁移或删除用户现有 E2E 报告与 `external/router/`。
- 所有写操作继续经过 OC Module API；Panel 不复制业务规则。
- 高风险动作不使用纯乐观 UI，成功状态以领域返回与刷新后的 Projection 为准。

## 5. 验证矩阵

| 要求 | 权威证据 |
| --- | --- |
| 生产数据真实可用 | Panel 页面查询契约测试 + `/api/overview`、`/api/work` 等资源响应 |
| WorkItem 闭环 | Domain/API 测试 + Panel 代理测试 + 浏览器旅程 |
| 新信息架构 | 路由/导航测试 + 多视口截图 |
| 不伪装空状态 | SectionState 契约测试 + 故障注入测试 |
| 性能 | Vite 构建产物与浏览器网络加载 |
| 可访问性 | Playwright 键盘/ARIA 断言 + 人工浏览器检查 |
| 无回归 | 现有 Python/TS/Playwright 门禁 |

## 6. 决策日志

- 2026-08-27：以人的工作闭环作为 IA 主轴；OC 模块作为二级资源域。
- 2026-08-27：生产事实修复先于视觉翻新。
- 2026-08-27：WorkItem 保持业务完成权威，Card/Run 下沉。
- 2026-08-27：旧深链接采用兼容映射，不立即破坏。

## 7. 实施结果与证据

### 事实链路

- Panel 从 OC App 分别装配 WorkItem、Board、Schedule、Desk、Memory、Notebook、Receipt、Storage、Infra 与 Project Intent；每个来源都带 `ok/state/detail/fetched_at`。
- `null/undefined` 表示未知或不可用，空数组/空对象只表示权威来源确认为空；全板失败不会再投影为“0 个进行中”。
- Snapshot 继续只携带索引和元数据，Card、Desk、Notebook 等正文仍经按需接口读取。
- Snapshot contract 会注入单源、部分源和全部 Board 失败，并锁定依赖来源的传播语义。

### 人类控制闭环

- OC App、Panel 代理和 Web 客户端已贯通 WorkItem 更新、要求修改、验收、取消与 Ledger 确认。
- 写入携带 `expected_revision`；403 权限、409 并发冲突、422 领域校验与 503 上游不可达保持为不同、可恢复的用户反馈。
- 详情页在动作后重新读取权威快照，并显示 Receipt、完整 Ledger 记录、证据与确认状态。
- 专注队列可直接回答 HITL；分诊收起/稍后按账号持久化，并通过串行队列避免快速操作覆盖。

### 信息架构与交互

- 桌面一级闭环为“今日 / 发起 / 工作 / 空间”；自动化、文件、知识、系统与设置作为明确的次级入口。
- 手机底栏固定四个主入口，并通过可聚焦、可按 Esc 关闭的“更多”菜单抵达全部次级页面。
- Today 将阻塞工作放入“等待你的判断”，来源不可用时显示未知而非“没有事项”。
- WorkItem 成为业务完成权威；Board、Card、Run、DAG 都从工作详情下钻。
- 系统健康逐源展示状态、原因和探测时间；存储收据使用独立响应式卡片，不复用业务卡片布局。

### 最终验证命令

```text
cd cockpit/web && npm run lint && npm run build
cd cockpit/web && npx playwright test --reporter=line
cd cockpit/web && npm run e2e:member
cd cockpit/web && npm run e2e:partner
cd cockpit/panel && npm run snapshot:check
PYTHONPATH=. .venv/bin/python oc_app/tests/check_*.py  # 实际按本次变更涉及的 9 个门禁逐项执行
```

实际浏览器服务使用 `VITE_OC_OFFLINE=1 npm run dev:vite -- --host 127.0.0.1 --port 5196 --strictPort` 启动；桌面、WorkItem、系统健康、390px Today 与手机更多菜单均已截图，桌面旅程另保存 Playwright trace。证据索引见 [`docs/evidence/cockpit/2026-08-27-refactor/README.md`](../evidence/cockpit/2026-08-27-refactor/README.md)。离线模式中的 Hands 接口会诚实显示 502，因为该模式没有启动真实 Panel，而不是伪装成空列表。

最终结果：Web lint 与 production build 通过；离线 Chromium 116/116；成员权限旅程 7/7；伙伴权限旅程 5/5；移动/断点复验 18/18；Panel Snapshot contract 通过；Account、Audit、HTTP、Infra、Facade、WorkPlan、WorkItem 共 9 个 Python 门禁通过。production `dist` 另经 Vite Preview 验证 Today、WorkItem、自动化与系统健康四条深链，均无页面运行时错误。首屏入口 Chunk 为 303.13 kB（gzip 95.45 kB）；Cytoscape 435.28 kB 保持独立懒加载 Chunk。
