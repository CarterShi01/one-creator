---
doc: execution-plan
title: "Cockpit Next 全量前端迁移最终执行计划"
status: approved-for-next-build
owner: cockpit
created: "2026-09-01"
implementation_state: m5-released-m6-today-in-progress
next_origin: "https://oc-next.enjoyapier.cloud/"
legacy_origin: "https://oc.enjoyapier.cloud/"
related:
  - cockpit-enterprise-ui-framework-cross-platform-research-brief.md
  - cockpit-ui-cross-platform-architecture-rfc-draft.md
  - cockpit-next-frontend-implementation-standard.md
  - ../research/cockpit-enterprise-ui-cross-platform-research-2026-09-01.md
  - ../design/30-interfaces/cockpit-floorplan-system-v1.md
  - ../../experiments/cockpit-enterprise-ui-poc/evidence/scenario-a-web-validation.md
---

# Cockpit Next 全量前端迁移最终执行计划

## 0. 计划结论

本计划采用绿地重建、平行运行、按大能力面接管的方式完成整个 Cockpit 前端迁移：

```text
现有 Cockpit
https://oc.enjoyapier.cloud/
cockpit/web/
        │
        │ 同一后端、Contract、Authority、对象 ID、URL 语义
        │
        ▼
Cockpit Next
https://oc-next.enjoyapier.cloud/
cockpit/web-next/
```

目标不是在旧应用里逐个替换 Button，也不是复制出第二套业务系统，而是：

1. 从零建设新的 UI、Shell、Floorplan 和平台适配；
2. 复用现有后端、业务 Contract、Authority、URL 和外部 Provider ownership；
3. 每个 Milestone 完成一组可实际使用的大能力面；
4. 每次完成后立即部署到 `oc-next.enjoyapier.cloud`，由 Founder 真实使用；
5. 根据真实使用调整后续 Surface、材料和子 Tab 的优先级；
6. 功能、质量和平台门槛全部通过后，将 `oc.enjoyapier.cloud` 切换到 Next；
7. 旧前端移动到 `oc-legacy.enjoyapier.cloud`，经过回退观察后退役。

本计划批准创建和持续建设 `cockpit/web-next`，不批准在迁移过程中改变既有 IA、业务 Authority、ACL、
后端数据模型或 Omnigent ownership。

> **2026-09-01 Founder 产品裁决：** Next 按独立新产品建设。与 Legacy 对齐的是功能原点、Contract、Authority、
> 对象 ID 与必要 URL 语义，不是旧页面的信息架构、交互细节或视觉实现。Legacy 回跳降为迁移期兜底，不再作为
> Next 的产品设计中心，也不阻塞新产品面继续向前。

### 当前执行状态（2026-09-01）

| Milestone | 状态 | 已落地证据 |
|---|---|---|
| M0 | 完成 | 25 个 Surface、55 个 Action、37 个 route fixture；`unknown=0` |
| M1 | 完成 | `m1-20260901b` 已发布到 Next 域名；HTTPS、API/SSE、SPA、缓存、CSP、桌面/手机、回退演练通过 |
| M2 | 完成 | 共享内核、Query、URL、Surface Resolver、Browser Bridge 与有界客户端状态通过严格构建和核心浏览器测试 |
| M3 | 完成 | Semantic Tokens、F0–F10、Cockpit patterns、全业务 fixture Storybook 目录及 Chromium/Firefox/axe 验收通过 |
| M4 | 已接受 | `m4-20260901a` 已发布并获 Founder 继续实施确认；六入口 Shell、Context Navigator/Trace、Back/Forward、登录恢复与手机导航通过 |
| M5 | 已发布 | `m5-20260901a` 已发布；Goals、Projects、Project 四材料、Task 写入及 Attempt/Session 控制已接真实 API；10 条 smoke、8 条 axe、1000 节点有界渲染和 1440/390 Firefox 视觉复核通过；等待 Founder 真实账号旅程确认 |
| M6 | 实施中 | Today 已接 Overview + Triage 权威，支持筛选、URL 定位、完成/稍后/撤销与 partial source；Knowledge/System 尚未开始 |

实施回执位于 `cockpit/web-next/migration/` 下的 milestone receipt。

---

## 1. 最终成功状态

迁移完成时必须同时满足以下条件。

### 1.1 产品完成

- 六个一级入口全部由 Next 实现：Today、Assistant、Workbench、Space、Knowledge、System；
- Space 的 Goals、Projects、Team、Infra 全部可用；
- Project 的 Overview、Intent、Memory、Tasks、Attempt/Session 链路全部可用；
- Team 的 Panorama、Build、Review、Run 全部可用；
- System 的 Connections、Files、Health、Architecture 全部可用；
- 现有稳定 URL 可以在 Next 直接打开、刷新、Back/Forward 恢复；
- 所有现有写操作在 Next 中有明确支持、明确跳转 Legacy，或有正式的退役决定；
- 桌面、手机、Windows 和 iOS 使用同一业务概念，但采用适合平台的页面变体；
- Omnigent 的 Session、Terminal、Files、Transcript、Diff 和内部导航仍由 Omnigent 拥有。

### 1.2 技术完成

- Web 主栈为 React 19 + TypeScript 6 + Vite 8 + TanStack Query 5 + Zustand 5 + PatternFly 6；
- 服务端状态、URL 状态、客户端 UI 状态、局部组件状态和业务流程状态有互斥的 ownership；
- L4 页面治理由 Cockpit Surface Manifest 和 F0–F10 Floorplan Contract 承担；
- `cockpit/web-next` 不依赖 React Aria Components、Tailwind 页面布局、Lucide 或 UI5 runtime；
- Graph 保留 Cytoscape/dagre，并提供 Accessible Index；
- Browser、Capacitor、Tauri 通过统一 Platform Bridge 接入；
- 业务 Surface 不直接拥有 Shell、全局导航、对象级 Tabs、跨平台 Drawer 或 Provider 容器；
- 新前端不复制后端事实，不建立 Next 专用数据库或权限模型。

### 1.3 发布完成

```text
正式入口    https://oc.enjoyapier.cloud/          → Cockpit Next
回退入口    https://oc-legacy.enjoyapier.cloud/   → 旧 Cockpit
迁移入口    https://oc-next.enjoyapier.cloud/     → 重定向正式入口或保留 preview channel
```

- 原 URL query 和 deep link 保持可用；
- 新旧版本可按同一对象相互跳转；
- 旧前端只在明确回退窗口内保留；
- 回退不需要数据库迁移或数据恢复。

---

## 2. 固定决策与可调整范围

### 2.1 迁移过程中不得改变

| 固定项 | 约束 |
|---|---|
| 一级 IA | Today / Assistant / Workbench / Space / Knowledge / System |
| Space IA | Goals / Projects / Team / Infra |
| Project materials | Overview / Intent / Memory / Tasks |
| Team lenses | Panorama / Build / Review / Run |
| System materials | Connections / Files / Health / Architecture |
| URL | 现有 query-param、push/replace、Back/Forward 语义 |
| Contract | 现有 Cockpit/OC App 合同，不由前端重新定义 |
| Authority | owner Module 和外部 Provider 保持事实解释权 |
| Authentication/ACL | 现有认证和后端授权为唯一安全边界 |
| Omnigent | 内部执行工作面继续归 Omnigent |

### 2.2 可以根据使用情况调整

- M5–M9 中业务 Surface 的先后顺序；
- 一个尚未支持的 material 何时启用；
- 桌面 detail 使用 side pane、full object 或 overlay；
- mobile 使用 list→detail、tree drill-in 或 focused queue；
- 某项低价值遗留能力是迁移还是正式退役；
- 新增稳定 material 的优先级；
- Capacitor 是否继续扩展，或按量化触发器转 Expo/React Native。

### 2.3 新增子 Tab 的门槛

只有同时满足以下条件才新增稳定 Tab：

1. 有独立且长期存在的用户目的；
2. 有稳定 URL；
3. 刷新后需要恢复；
4. 可以独立测试和授权；
5. 不是排序、过滤、视图切换或临时状态。

`Board/List`、`All/Running/Blocked`、排序、密度等继续作为 view/filter，不升级为稳定 Tab。

---

## 3. 目标代码结构

```text
cockpit/
├── contract/                         # 现有稳定 Contract
├── frontend-core/                    # 新旧前端可共享的纯前端内核
│   ├── package.json
│   └── src/
│       ├── contract-adapters/
│       ├── domain/
│       ├── route-manifest/
│       ├── route-codec/
│       ├── error-taxonomy/
│       ├── design-tokens/
│       ├── test-fixtures/
│       └── test-scenarios/
├── web/                              # 现有 Legacy 前端
├── web-next/                         # 全新 Web/响应式前端
│   ├── package.json
│   ├── vite.config.ts
│   ├── tsconfig.json
│   ├── index.html
│   ├── public/
│   ├── src/
│   │   ├── app/                     # 唯一 composition root、Providers、启动和错误边界
│   │   ├── routing/                 # URL codec adapter、history、resolver、恢复策略
│   │   ├── query/                   # QueryClient、keys、API adapter、mutation policy
│   │   ├── state/                   # 有界 Zustand stores；只放跨组件客户端 UI 状态
│   │   ├── platform/                # PlatformBridge 接口及 Browser 实现
│   │   ├── design/                  # semantic tokens、theme adapter、全局样式层
│   │   ├── ui/
│   │   │   ├── enterprise/          # 唯一可直接导入 PatternFly 的组件边界
│   │   │   └── patterns/            # Cockpit-owned、无业务对象知识的交互模式
│   │   ├── floorplans/              # F0–F10 slot compiler 与响应式变体
│   │   ├── surfaces/                # 按产品 Surface 垂直分模块
│   │   │   ├── today/
│   │   │   ├── assistant/
│   │   │   ├── workbench/
│   │   │   ├── space/
│   │   │   │   ├── goals/
│   │   │   │   ├── projects/
│   │   │   │   ├── team/
│   │   │   │   └── infra/
│   │   │   ├── knowledge/
│   │   │   └── system/
│   │   ├── legacy-bridge/           # origin switch；不得导入 Legacy React 组件
│   │   └── test/                    # 跨模块测试工具；业务 fixture 仍就近放置
│   ├── storybook/
│   ├── e2e/
│   ├── scripts/                     # architecture/state/bundle verification
│   └── dist/
├── ios-next/                         # Capacitor 容器；消费 web-next/dist
│   ├── capacitor.config.ts
│   └── ios/
└── windows-next/                     # Tauri 容器；消费 web-next/dist
    ├── src-tauri/
    └── tauri.conf.json
```

依赖方向：

```text
surfaces
   ↓
floorplans + cockpit-owned UI patterns
   ↓
PatternFly public API
   ↓
React DOM

surfaces → frontend-core → Contract/API
platform-specific code → PlatformBridge implementation
```

模块内部固定模板：

```text
surfaces/space/projects/
├── index.ts                         # 唯一公开 API
├── projects.surface.ts              # manifest/floorplan/route registration
├── projects.queries.ts              # 只声明 query options；不持有第二份数据
├── projects.commands.ts             # 调用共享 Contract/API 的用例编排
├── projects.selectors.ts            # 纯派生逻辑
├── model.ts                         # 本模块 UI model；不得复制后端 Contract
├── ui/                              # 本 Surface 的业务组件
├── __fixtures__/
├── __tests__/
└── projects.stories.tsx
```

企业级目录不是“看起来整齐”的建议，而是 CI 硬约束：

1. 每个模块只有 `index.ts` 是公开入口；禁止跨模块 deep import；
2. `app` 可以组合所有层，底层不得反向导入 `app` 或 `surfaces`；
3. `surfaces` 之间不得互相导入 UI；复用能力下沉到 `frontend-core`、`floorplans` 或 `ui/patterns`；
4. 根目录禁止出现无 ownership 的 `components/`、`hooks/`、`utils/`、`common/` 大杂烩；
5. query key、route key、store key 均有集中 registry 和类型闭集；不得用随手字符串创建第二套命名；
6. 单元测试、fixture、Story 与模块就近放置；跨 Surface 旅程放 `e2e/`；
7. `scripts/check-architecture.mjs` 在 CI 检查依赖方向、公开 API、循环依赖和禁用 import；
8. 完整规则及示例以 `cockpit-next-frontend-implementation-standard.md` 为实施依据。

禁止方向：

```text
PatternFly → business surface
business surface → PatternFly internal CSS selector
business surface → window.__TAURI__ / Capacitor API
web-next → legacy React component
frontend-core → DOM / PatternFly / platform runtime
```

---

## 4. 技术栈与依赖策略

### 4.1 M1 即安装

```text
runtime
├── react 19.2.7
├── react-dom 19.2.7
├── typescript 6.0.2
├── vite 8.1.1
├── @vitejs/plugin-react 6.0.3
├── @tanstack/react-query 5.102.6
├── zustand 5.0.15
├── @patternfly/react-core 6.6.1
└── @patternfly/react-icons 6.6.1

verification
├── @playwright/test
├── storybook / @storybook/react-vite
├── @storybook/addon-a11y
├── axe-core
└── oxlint
```

版本在 `package-lock.json` 精确锁定。升级必须单独产生视觉、a11y、route 和 bundle 证据。

### 4.2 到对应 Milestone 才安装

| 依赖 | 引入 Milestone | 条件 |
|---|---|---|
| cytoscape / cytoscape-dagre | M8 | Team/System Graph 开始实现 |
| Capacitor 8 | M10 | Web mobile variants 已完整可用 |
| Tauri 2 | M11 | Web keyboard/dense/Omnigent 已稳定 |

### 4.3 不进入 web-next

- UI5 Web Components runtime；
- React Aria Components；
- Tailwind 页面布局；
- Lucide React；
- Redux；
- 无边界的单一 Zustand “god store”，以及把 Query/URL/表单/业务事实复制进 Zustand；
- React Router 替换现有 URL 语义；
- Flutter 或 RN Windows 单 Renderer。

---

## 5. 交付节奏与状态模型

### 5.1 Milestone 发布纪律

每个 Milestone：

1. 在当前主线创建范围明确的实现分支；
2. 完成代码、测试、证据和文档；
3. 合并后立即部署 `oc-next.enjoyapier.cloud`；
4. Founder 用真实数据完成指定旅程；
5. 记录接受、调整或退回；
6. 打标签 `cockpit-next-mXX`；
7. 再进入下一个 Milestone。

因为是单人测试，不建立复杂用户百分比灰度，也不要求每个小组件独立发布。一个 Milestone 可以一次迁移多个相关
Surface，但不得跨越自己的验收门。

### 5.2 Surface 状态

在 `cockpit/web-next/surfaces.yaml` 维护：

```yaml
- id: space.project.tasks
  legacy_match: "v=map&kind=projects&obj=project:*&ptab=work"
  floorplan: F6-board-object
  priority: 10
  support:
    desktop: complete
    mobile_web: complete
    write: preview
    ios: pending
    windows: pending
  default_origin: next
  evidence:
    - e2e/project-tasks.spec.ts
    - storybook/F6ProjectTasks.stories.tsx
```

闭集：

```text
pending → skeleton → read → write-preview → complete → default-next → retired-legacy
```

### 5.3 未支持页面的处理

Next 的六个一级入口从 M4 起始终完整显示。尚未实现的页面不得伪造空白 UI，必须显示：

```text
该 Surface 尚未进入 Cockpit Next
[在 Legacy 中打开同一页面]
```

链接保留 pathname、query 和 hash，只替换 origin。

---

## 6. Milestone 总览

| Milestone | 名称 | 关键结果 | 完成后可做什么 |
|---|---|---|---|
| M0 | 迁移控制面 | 全量 Surface/Action/Route 矩阵 | 知道必须迁什么、可以退役什么 |
| M1 | Next 工程与公网部署 | `web-next` 可构建并部署新域名 | 真实访问独立新应用 |
| M2 | 共享内核与路由 | Contract/Query/URL/Manifest/Bridge 稳定 | 新页面可使用真实数据和稳定深链 |
| M3 | 设计系统与 Floorplan | PatternFly 主题、F0–F10、状态体系 | 页面不再自由拼装 |
| M4 | Shell 与导航 | 六入口、Context Trace、新旧互跳 | Next 成为可持续扩展的应用壳 |
| M5 | Space + Project 核心 | Goals、Projects、Project 四材料、Task/Session | Next 开始承担日常核心工作 |
| M6 | Today + Knowledge + System | 分诊、阅读、Files、Connections、Health | 大部分日常查看和判断转到 Next |
| M7 | Assistant + Automation | Chat、Session、Job、Capabilities | 助理和自动化工作进入 Next |
| M8 | Team + Infra + Architecture | Graph、Accessible Index、dense operations | 复杂图、树、表能力补齐 |
| M9 | Workbench + Omnigent | Runtime resource、Execution、Provider boundary | 完整执行链路可用 |
| M10 | Mobile Web + Capacitor iOS | 全量 focused workflow、真机壳 | 手机成为正式操作入口 |
| M11 | Tauri Windows | 桌面容器、文件、协议、签名 | Windows 成为正式桌面入口 |
| M12 | 全量质量与切换演练 | parity、a11y、性能、安全、回退 | 满足正式域名切换条件 |
| M13 | 正式域名切换与 Legacy 退役 | `oc` → Next、`oc-legacy` 回退 | 完成整个迁移 |

---

# Milestone 0：建立迁移控制面

## 目标

把“全量迁移”从模糊目标变成可追踪的 Surface、Action、Route 和验收矩阵。此 Milestone 不重写 UI。

## 实施步骤

### M0.1 冻结 Screen Graph

从现有 `surface.ts`、`nav.ts`、`url.ts`、`Shell.tsx` 和 E2E 汇总每个稳定 route：

- 一级入口；
- 页面/对象；
- material/tab/lens/axis；
- detail 参数；
- view/filter 参数；
- legacy migration 参数；
- Back/replace 规则。

输出机器可读 `surfaces.yaml`，不得只保留 Markdown 表格。

### M0.2 建立 Action Inventory

逐页面记录：

- read/query；
- create/update/delete；
- approve/trigger/run/cancel/retry；
- file/clipboard/download；
- external/Omnigent handoff；
- 所需权限和 Authority；
- 成功、失败、partial、unavailable 结果。

### M0.3 标记迁移处理

每项能力标记：

```text
migrate        必须在 Next 实现
redirect       暂时跳 Legacy
provider       由 Omnigent/外部系统拥有
retire         正式决定退役
unknown        必须先调查，不能默认删除
```

### M0.4 建立现有基线

为每个页面族保存：

- 1440、1024、390 截图；
- direct URL；
- Playwright snapshot；
- API 请求列表；
- 核心用户旅程；
- 当前 bundle/build 数据；
- 已知缺陷，不把 Legacy 缺陷变成 Next 必须复制的行为。

### M0.5 排定优先级

默认按本计划 M5–M9；Founder 可以调整 `priority`，但依赖顺序不变：

```text
Contract/Route → Floorplan/Shell → Surface → Platform Container → Cutover
```

## 交付物

- `cockpit/web-next/surfaces.yaml` 初版；
- action inventory；
- route compatibility fixtures；
- Legacy visual/E2E baseline；
- retire/redirect/unknown 清单。

## 验收门槛

- 现有稳定 route 100% 有登记；
- 每个写操作都有 Authority 和迁移处理；
- 不存在“以后再看看”但没有 owner/status 的页面；
- Project 深链、Team lenses、Infra axes、System materials 全部进入矩阵。

---

# Milestone 1：创建 Next 工程与公网部署

## 目标

创建完全独立的 `cockpit/web-next`，部署到已经建立的 `https://oc-next.enjoyapier.cloud/`，证明构建、HTTPS、
SPA fallback 和现有服务代理链路可用。

## 实施步骤

### M1.1 创建工程

- 创建独立 `package.json`、lockfile、TS/Vite 配置；
- 固定 React/TS/Vite/Query/Zustand/PatternFly 版本；
- 配置 `strict`、路径 alias 和独立 `dist`；
- 建立 `dev/build/preview/lint/storybook/e2e/audit:a11y` scripts；
- 按第 3 节创建所有顶层目录、模块 README/ownership 和 architecture checker；
- 不从 Legacy 复制 `index.css` 或 UI components。

### M1.2 建立最小页面

首页显示：

```text
Cockpit Next
channel: next
build revision
API connectivity
current principal
legacy link
```

这不是营销 landing，而是部署和身份探针。

### M1.3 配置环境

```env
VITE_APP_CHANNEL=next
VITE_APP_ORIGIN=https://oc-next.enjoyapier.cloud
VITE_LEGACY_ORIGIN=https://oc.enjoyapier.cloud
VITE_API_BASE=/api
```

敏感凭据不得进入 `VITE_*`。

### M1.4 验证腾讯云站点

- HTTPS 和证书链；
- `index.html` no-cache；
- hash assets immutable cache；
- 任意 SPA path 返回 `index.html`；
- 现有 API、WebSocket、登录和 Omnigent proxy 规则；
- CSP、CORS、CSRF、OAuth redirect；
- gzip/brotli；
- 独立 access/error log。

### M1.5 建立发布脚本

新增受控 release 命令：

```text
build → verify artifact → upload versioned dir → atomic symlink/switch → smoke → receipt
```

保留上一版本静态产物，支持立即回滚；不触碰 `oc.enjoyapier.cloud`。

### M1.6 建立 CI 门

每次合并至少运行：

- TypeScript build；
- Oxlint；
- dependency/license check；
- unit/contract tests；
- Storybook build；
- Playwright smoke；
- bundle report。

## 交付物

- `cockpit/web-next/`；
- 独立 lockfile；
- Next deployment/release script；
- `oc-next` 部署收据；
- build/bundle baseline。

## 验收门槛

- 公网新域名返回 Next，不影响 Legacy；
- `/non-existent-spa-route?x=1` 可加载应用并保留 query；
- API 身份与 Legacy 一致；
- WebSocket/stream smoke 通过；
- Console 0 error；
- release rollback 演练通过。

## 回退

只回退 `oc-next` 静态版本；Legacy 不受影响。

---

# Milestone 2：共享前端内核、Query、URL 与 Platform Bridge

## 目标

让 Next 使用同一业务事实和 URL，而不导入 Legacy UI。建立后续所有 Surface 共同依赖的纯内核。

## 实施步骤

### M2.1 创建 `frontend-core`

只允许纯 TypeScript：

- Contract adapter；
- domain selector/command；
- route codec；
- Surface Manifest schema；
- error taxonomy；
- semantic token types；
- fixtures/scenarios。

禁止 React、DOM、PatternFly、Capacitor、Tauri。

### M2.2 共享而不破坏 Legacy

- 优先从现有代码提取纯模块；
- 原路径保留兼容 re-export，避免同时大改 Legacy；
- 用 golden tests 证明提取前后 URL/API payload 相同；
- 不复制 `calculateGap/canRun/stateLabel` 等业务推导。

### M2.3 建立 Query 层

- 单一 `QueryClient`；
- query key registry；
- typed API client；
- normal/error/partial/unavailable/stale 模型；
- mutation receipt、invalidate 和 optimistic update 规则；
- authentication failure 的全局恢复路径。

### M2.4 建立 URL codec

覆盖现有 route key：

```text
v, assistant, assistant_session, job, workbench, session,
kind, area, obj, dim, group, q, ptab, intent, doc, task,
lens, team_layer, team_node, axis, bucket, knowledge, note,
system, desk_path, source, role_surface, role_ref, runtime_resource
```

明确每个参数使用 push、replace 还是 local persistence。

### M2.5 建立 Surface Resolver

输入 URL 和平台能力，输出：

```ts
interface SurfaceResolution {
  surfaceId: string;
  floorplan: FloorplanId;
  context: ContextSegment[];
  slots: SlotId[];
  detail?: DetailIntent;
  restoration: RestorationPolicy;
  support: SupportState;
}
```

### M2.6 建立 Browser Platform Bridge

统一接口至少包含：

- `openExternal`；
- `copyText`；
- `pickFile/saveFile`；
- `notify/share`；
- `handleDeepLink`；
- `safeArea`；
- `platformKind/capabilities`。

业务代码不得直接检测 UA 或平台全局对象。

### M2.7 新旧互跳

实现 origin switch，完整保留 pathname/search/hash；Next 任意未支持 Surface 可打开 Legacy 同一位置。

### M2.8 建立客户端状态层

引入 Zustand 5，但只建立三个有界 store，不建立全应用大仓库：

```text
preferences.store       可持久化：theme、density、context-nav collapsed 等显示偏好
app-session.store       不持久化：command palette、全局 app overlay 等壳层会话
workspace-ui.store      按 workspace/provider 实例化：tree expanded、pane size、临时布局
```

实施要求：

- 使用 vanilla `createStore` + React Provider/selector；workspace store 不得成为隐式 singleton；
- 只订阅最小 selector；actions 与 state 类型分离；派生值使用 selector，不重复写回；
- persist 只允许白名单字段，必须有 namespace、schema version、migration 和 clear/reset；
- modal 是否打开默认留在拥有它的组件；只有跨 Shell 调用的 app overlay 才进入 `app-session`；
- 当前业务对象、material、filter/detail 若需要分享、刷新或 Back 恢复，必须在 URL，不得复制进 store；
- Query data、mutation result、principal/ACL、表单字段和 domain workflow 不得进入 store；
- 建立 hydration、migration、scope isolation、selector rerender 和 URL/Query 不重复的测试。

## 交付物

- `cockpit/frontend-core`；
- route codec golden tests；
- Surface Manifest schema/resolver；
- Query/API layer；
- Browser Platform Bridge；
- Legacy/Next link utility。
- `state/` 三类有界 store、状态 ownership registry 与 persistence migrations；

## 验收门槛

- Legacy 与 Next 对同一 fixture 生成相同 canonical route；
- 所有已登记 route 可 resolve，不依赖 UI；
- direct URL、refresh、Back、Forward 自动测试通过；
- Contract payload 无复制模型；
- `frontend-core` 在 Node 环境可测试，不依赖浏览器。
- 状态 ownership 检查通过；随机抽查任一字段能回答唯一 owner，Query/URL 与 Zustand 无镜像副本；
- 两个 workspace store 实例互不污染，持久化旧版本可迁移或安全丢弃。

---

# Milestone 3：设计系统、PatternFly 边界与 F0–F10 Floorplan

## 目标

把研究设计变成可复用代码。完成后，业务 Surface 只填 slot，不再自行发明页面结构。

## 实施步骤

### M3.1 落地 Semantic Tokens

建立 source tokens：

- canvas/workspace/instrument；
- graphite/steel/trace/attention/critical；
- typography；
- spacing/density；
- border/radius/elevation；
- focus/motion；
- safe area；
- light/dark/high-contrast intent。

生成 CSS custom properties；PatternFly 只通过公开 token/变量映射。

### M3.2 建立 CSS 层级

```text
reset/framework
→ cockpit tokens
→ floorplan layout
→ cockpit pattern
→ surface-specific styles
```

禁止：

- 覆盖 PatternFly hash/internal selector；
- 在 Surface 中重新定义全局 token；
- 多层卡片、任意圆角和未声明颜色；
- 将 Legacy CSS 导入 Next。

### M3.3 建立 UI boundary

- `floorplans/` 和 `ui/enterprise/` 可以导入 PatternFly；
- `surfaces/` 只能导入允许的 Cockpit UI API；
- 编写 lint/boundary script，并强制模块公开 API 和层级依赖方向；
- 只包装需要稳定业务语义或跨平台行为的组件，不复制 PatternFly 全 API。

### M3.4 实现 F0–F10 骨架

每个 Floorplan 完成：

- TypeScript props/slot schema；
- desktop/laptop/phone 结构；
- loading/empty/error/partial/unavailable；
- focus/restoration hooks；
- Storybook fixture；
- accessible landmarks/name；
- route/detail contract。

### M3.5 建立 Cockpit-owned patterns

- Context Trace；
- Identity + Judgement band；
- Evidence Footer；
- Accessible Index；
- Embedded Workbench Boundary；
- mobile top app bar/bottom navigation；
- unsupported-surface handoff。

### M3.6 Storybook 页面实验室

至少覆盖：

- 1440、1024、390；
- 中文短/长文本；
- 0/1/1000 items；
- normal/loading/empty/error/partial；
- reduced motion；
- dark/high contrast intent。

## 交付物

- token source/generated CSS；
- PatternFly theme adapter；
- F0–F10 React implementations；
- Cockpit-owned patterns；
- Storybook floorplan catalogue；
- UI boundary lint。

## 验收门槛

- F0–F10 每个都有真实业务 fixture，不只显示 Lorem ipsum；
- 390px 不出现桌面 Tree + Detail 挤压；
- 关键触控目标 ≥44px；
- focus-visible 和 reduced-motion 生效；
- axe 无 critical/serious；
- 业务 fixture 不导入 PatternFly。

---

# Milestone 4：Next Shell、六入口、Context Navigator 与恢复

## 目标

完成稳定应用壳。此后新增 Surface 不再修改全局 Shell。

## 实施步骤

### M4.1 全局导航

实现六个一级入口，保持命名和顺序；desktop 使用 global rail，phone 使用四个高频入口 + More，不删除 Knowledge/System。

### M4.2 Context Navigator

- Space resource tree；
- search/filter；
- expanded state 与 selected route 分离；
- desktop sidebar、laptop side sheet、phone full-height drill-in；
- 选中资源后保持对象 route。

### M4.3 Context Trace

将 Global → Domain → Object → Material → Detail → Provider 编码为可返回节点；宽屏为窄轨，laptop 为 compact trace，
phone 为 back/title/depth menu。

### M4.4 Surface workspace

- resolver 驱动 floorplan；
- route-level lazy loading；
- unsupported surface 打开 Legacy；
- top-level error boundary；
- offline/network/auth state；
- page title、landmark、skip link。

### M4.5 恢复策略

- route push/replace；
- tree expanded persistence；
- list/reader scroll；
- drawer/push-detail close；
- Back 后 focus return；
- refresh 后 object/material/detail 恢复。

### M4.6 新旧对照入口

Next 全局提供“在 Legacy 中打开”；Legacy 可暂时通过独立小改动增加“在 Next 中打开”。如果暂不修改 Legacy，则先由
Next 单向返回。

## 交付物

- production-ready F0 Shell；
- 六入口导航；
- Context Navigator/Trace；
- unsupported fallback；
- route restoration tests。

## 验收门槛

- 六个入口均有可访问页面或明确 Legacy handoff；
- 任意 route 不出现空白屏；
- 1440/1024/390 无横向页面溢出；
- Back/Forward/refresh/focus restoration 通过；
- Shell 不拥有业务 query 或自行推断 Authority。

---

# Milestone 5：Space 与 Project 核心工作闭环

> **执行状态（2026-09-01）：已发布，等待 Founder 真实旅程确认。** 七个 Space/Project Surface已从 `pending` 升为 `read` 或
> `write-preview`。Next 原生完成 Identity → Gap → Next → Evidence 决策脊柱；Legacy 不参与这七个面的
> 正常旅程，仅在其他尚未实施的 Surface 保留迁移兜底。

## 目标

一次完成最重要的日常工作线，使 Next 从框架演示变成可实际使用的 Cockpit。

## 实施步骤

### M5.1 Space resource model

接入真实 Goals、Projects、Team、Infra resource index；支持 search、group、category/area dimension 和 canonical object ref。

### M5.2 Goals

- Goal/Area 列表和对象；
- current gap、status、horizon、project relations；
- read/write actions 按现有 Contract；
- desktop object workspace、mobile focused object。

### M5.3 Projects index

- category/area 分组；
- query search；
- active/closed 等现有状态；
- object identity 和 truth source；
- 保留现有 `kind/dim/group/q/obj` URL。

### M5.4 Project Overview

实现 F2 Object Workspace 固定顺序：

```text
Identity → Goal/Gap/Next → Object Nav → Overview Material → Evidence
```

### M5.5 Project Intent

- Intent/Constraint/Assumption/Evidence hierarchy；
- selected node URL；
- search ancestor；
- desktop tree-detail；
- mobile level drill-in；
- 1000+ 节点/virtualization 实验在真实 Next 代码完成。

### M5.6 Project Memory

- document index + reader；
- selected doc URL；
- code block/long text；
- scroll restoration；
- file/truth authority。

### M5.7 Project Tasks

- Board/List/DAG view；
- Task 状态、依赖、owner、evidence；
- desktop side detail；
- mobile push detail；
- Task create/update/transition；
- direct URL、Back 和 focus return。

### M5.8 Attempt/Session

- 从 Task 启动 Attempt；
- 展示 Prefect/Runner/Session ref；
- partial/failure/retry/cancel；
- 进入 Omnigent 前保留 Cockpit context；
- 不复制 Omnigent 内部状态。

### M5.9 Founder 使用闭环

在 Next 完成一次真实旅程：

```text
进入 Project → 判断 Gap → 查看 Intent/Memory → 创建或选择 Task
→ 启动 Attempt → 打开 Session → 返回 Project Tasks
```

## 交付物

- Goals/Projects Next surfaces；
- Project 四材料完整实现；
- Task/Attempt/Session 旅程；
- Tree 1000+ 节点证据；
- desktop/mobile screenshots 和 E2E。

## 验收门槛

- Project 现有四材料不依赖 Legacy；
- 核心写操作生成与 Legacy 相同 Contract receipt；
- 真实 `algorithm_practice` 可完成全旅程；
- 390px 一次只显示 list 或 detail；
- 所有 Authority/unavailable 明确可见；
- Founder 同意将 Project 默认使用 Next。

---

# Milestone 6：Today、Knowledge 与 System 日常面

> **执行状态（2026-09-01）：M6.1 已完成本地实现。** `today.attention` 已升为 `write-preview`，默认首页不再
> 依赖 Legacy。M6.2–M6.6 继续按 Knowledge → System 顺序实施，待整个 M6 质量闸通过后统一发布。

## 目标

补齐每日分诊、知识阅读和系统状态，使大多数“查看、判断、轻操作”不再需要 Legacy。

## 实施步骤

### M6.1 Today

- 当前方向和 attention summary；
- actionability filters；
- source filters；
- list/queue mode；
- message locate URL；
- decision/action/undo；
- empty/unavailable source。

### M6.2 Knowledge Memory

- knowledge index；
- selected document；
- Reader；
- search；
- provenance/freshness；
- desktop index-reader、mobile list→reader。

### M6.3 Notebook

- notebook tree/index；
- `note` path URL；
- read-only authority；
- markdown/code/media；
- scroll and selection restore。

### M6.4 System Connections

- connection status；
- authentication handoff；
- unavailable/expired/error；
- allowed configuration actions；
- secret 永不进入浏览器可读配置。

### M6.5 System Files

- file tree；
- `desk_path` route；
- reader/download；
- directory boundary；
- mobile drill-in；
- Browser Platform Bridge file actions。

### M6.6 System Health

- sources；
- healthy/degraded/unavailable/unknown 分离；
- failure detail；
- evidence timestamp；
- refresh/retry；
- 不把缺数据渲染为绿色正常。

## 交付物

- Today 完整入口；
- Knowledge Memory/Notebook；
- System Connections/Files/Health；
- daily-use E2E。

## 验收门槛

- Founder 可在 Next 完成每日分诊和知识阅读；
- Today 的 filter/view 不被错误建成稳定 Tab；
- Files/Notebook 保持原 Authority；
- System Health 对 unknown/unavailable 表达正确；
- 390px 无多栏压缩和横向溢出。

---

# Milestone 7：Assistant、Automation 与 Capabilities

## 目标

把对话、Automation 和能力发现迁入 Next，并验证 streaming、长会话和运行状态。

## 实施步骤

### M7.1 Assistant Shell

保留 Chat / Automation / Capabilities 三个稳定面；不把临时 model/tool/filter 状态升级为一级页面。

### M7.2 Chat

- session list/current session；
- `assistant_session` URL；
- streaming response；
- stop/retry/error/reconnect；
- message action/source；
- long conversation virtualization；
- mobile composer/keyboard/safe area intent。

### M7.3 Automation

- Job list/object；
- create/edit/enable/disable/run；
- run history和状态；
- selected `job` URL；
- form validation；
- trigger receipt；
- retry/cancel/error。

### M7.4 Capabilities

- Capability、Skill、MCP、Plugin 分层展示；
- source/owner/availability；
- 不在前端重建服务端 capability model；
- unsupported management action 明确 handoff。

### M7.5 Streaming 与网络专项

- reverse proxy buffering；
- WebSocket/SSE；
- reconnect；
- tab background/foreground；
- authentication refresh；
- partial transcript；
- offline/retry。

## 交付物

- Assistant Chat；
- Automation CRUD/run；
- Capabilities browser；
- streaming/network evidence。

## 验收门槛

- 可在 Next 新建会话并恢复深链；
- Automation 写操作有 receipt，不重复触发；
- streaming 断线不会伪造完成；
- 手机键盘不遮 composer/primary action；
- 长会话和 run history 不造成 page scroll 爆炸。

---

# Milestone 8：Team、Infra、System Architecture 与复杂控制台

## 目标

完成最复杂的 Graph、Tree、Dense Operations，补齐场景 B–D 的最终框架证据。

## 实施步骤

### M8.1 Team Panorama

- layer/filter/search；
- Cytoscape/dagre lazy load；
- selected `team_node` URL；
- node detail；
- graph viewport restoration；
- canvas 与 accessible index 同步。

### M8.2 Team Build/Review/Run

- 四 Lens 保持稳定 route；
- Build 配置和关系；
- Review 判断和 evidence；
- Run 运行状态；
- 不把 Lens 内过滤器变成新 Tab。

### M8.3 Infra

- bucket/layer/gap/backing axes；
- search/bucket selection；
- dense table；
- exception band；
- resource detail；
- error/partial/unavailable；
- 1440/1024/Windows scale intent。

### M8.4 System Architecture

- role surface architecture/runtime；
- `role_ref` tree-detail；
- search ancestor；
- graph/index/detail；
- 只读架构 Authority；
- 不从目录临时推断产品 Role。

### M8.5 Dense/Graph 性能

- 1000+ tree；
- large table；
- graph node/edge stress fixture；
- route-level lazy chunk；
- Cytoscape 不进入普通页面首屏；
- keyboard index；
- selected item/detail restore。

## 交付物

- Team 四 Lens；
- Infra 四 Axis；
- System Architecture；
- graph + accessible index；
- dense/tree/graph 性能证据。

## 验收门槛

- 无鼠标可从 Accessible Index 定位节点并打开详情；
- Tree 1000+ fixture 可搜索并显示 ancestor；
- dense table 在 200% 缩放仍可完成核心动作；
- Graph/large table 按 route lazy load；
- Team/Infra/System URL 与 Legacy 兼容。

---

# Milestone 9：Workbench、Runtime Center 与 Omnigent 边界

## 目标

完成最深执行路径和外部工作面集成，使 Next 覆盖 Cockpit → Task → Attempt → Session → Omnigent。

## 实施步骤

### M9.1 Workbench Center

- runtime resource index；
- Project/Runner/Hand/Agent/Host 类型；
- `runtime_resource` URL；
- dense status；
- selected resource detail；
- error/partial/unavailable。

### M9.2 Execution

- `session` route；
- Cockpit-owned context/attempt/session header；
- loading/auth/provider error；
- return to originating Task；
- refresh and Back restoration。

### M9.3 Embedded Workbench Boundary

明确三层：

```text
Cockpit Context/Header
Provider Boundary/State
Omnigent-owned Workbench
```

不得在 Cockpit 复制 Terminal/Files/Transcript/Diff 内部导航。

### M9.4 浏览器集成专项

- login/cookie；
- iframe/CSP/frame-ancestors；
- internal/external link；
- clipboard；
- upload/download；
- focus entry/exit；
- keyboard trap；
- refresh/re-auth；
- provider unavailable。

### M9.5 完整执行旅程

```text
Space → Project → Tasks → Task → Attempt → Session
→ Omnigent Terminal/Files → Back → Task detail
```

## 交付物

- Workbench Center；
- Execution；
- Omnigent container/boundary；
- provider integration evidence。

## 验收门槛

- 浏览器中完整执行旅程通过；
- Provider 登录态和下载可用；
- Back 返回正确 Task，不丢 context；
- Omnigent 内部 route 没有被 Cockpit 重新实现；
- provider unavailable 时不会出现空 iframe 假成功。

---

# Milestone 10：全量 Mobile Web 与 Capacitor iOS

## 目标

此前每个 Surface 已随 Milestone 实现 390px variant；本阶段统一打磨 mobile navigation，并把它装入真实 iOS 容器。

## 实施步骤

### M10.1 Mobile parity audit

逐 Surface 检查：

- stable navigation；
- list→detail；
- tree drill-in；
- dense table semantic list；
- graph accessible index；
- reader；
- form/keyboard；
- primary action；
- provider handoff。

“支持”指业务意图可完成，不要求桌面布局相同。

### M10.2 统一手机 Shell

- safe-area app bar；
- Today/Assistant/Workbench/Space/More bottom navigation；
- Knowledge/System 在 More；
- platform/system Back 与 route stack 一致；
- depth menu；
- modal/sheet/focus 规则。

### M10.3 创建 `ios-next`

- Capacitor 8；
- `webDir` 指向经过验证的 Next build；
- app identifier、icon、splash；
- debug/release config 分离；
- 不把密钥打入 Web bundle。

### M10.4 Platform Bridge iOS 实现

- Universal Link；
- share；
- clipboard；
- file picker/save；
- notification；
- safe area；
- external browser；
- network state；
- app foreground/background。

### M10.5 iOS 真机专项

- 登录和重新登录；
- 键盘弹出/收起；
-旋转；
-后台恢复；
-弱网/断网；
-下载/上传；
-VoiceOver；
-Omnigent link/embedded policy；
-Universal Link direct open。

### M10.6 Native 转向触发器

只有出现以下证据才启动 Expo/RN Renderer：

- focused workflow 成功率低于 95%；
- 必需 native bridge 缺三项以上；
- 核心功能要求长期离线/后台执行；
- WebView 键盘、性能或可访问性存在不可规避 blocker。

## 交付物

- mobile parity matrix；
-统一 mobile Shell；
-Capacitor iOS app；
-真机测试报告；
-App deep-link/bridge evidence。

## 验收门槛

- 所有核心业务意图在手机有完成路径；
- 390px 无页面级横向滚动；
- 触控目标 ≥44px；
- 键盘不遮 primary action；
- Universal Link 打开正确 Surface；
- VoiceOver 可完成核心旅程；
- 未触发 native 转向，或已有明确转向决定。

---

# Milestone 11：Tauri Windows

## 目标

用同一 Next Web 应用提供 Windows 正式桌面容器，不复制 UI Renderer。

## 实施步骤

### M11.1 创建 `windows-next`

- Tauri 2；
- WebView2；
- dev/release config；
- app identity/icon；
-只加载受控 origin/build；
-权限 allowlist 最小化。

### M11.2 Platform Bridge Windows 实现

- protocol deep link；
- open external；
- file picker/save；
- clipboard；
- notification；
- window state；
- optional pop-out；
- update channel。

### M11.3 Windows UX

- keyboard-first；
- 100/150/200% scale；
- high contrast；
- Narrator；
- window resize/min size；
- multiple monitor/DPI；
- file path and download。

### M11.4 Omnigent/WebView2

- login/cookie；
- nested Web content；
- focus；
- keyboard shortcuts；
- terminal input；
- file download；
- external link。

### M11.5 发行

- signed build；
- installer；
- update/rollback；
- version/revision；
- crash/log path；
- permission documentation。

## 交付物

- Tauri Windows app；
- Platform Bridge；
- signed install artifact；
- scale/a11y/Omnigent evidence；
- update/rollback receipt。

## 验收门槛

- 100/150/200% 下核心任务可完成；
- deep link 打开正确 Surface；
- file/clipboard/notification 可用；
- Omnigent 无不可规避 WebView2 blocker；
- signed install 和 rollback 通过。

---

# Milestone 12：全量质量、Parity 与正式切换演练

## 目标

停止增加大功能，证明 Next 已经可以接管正式域名。

## 实施步骤

### M12.1 Surface/Action parity

逐行关闭 `surfaces.yaml`：

- 所有 migrate 项为 complete；
- redirect 项有期限；
- provider 项有正确边界；
- retire 项有正式理由；
- unknown 为 0；
- 写操作、错误和 receipt 一致。

### M12.2 Route compatibility

对 Legacy 稳定 URL 批量验证：

- Next direct open；
- canonical query；
- legacy params migration；
- refresh；
- Back/Forward；
- object/material/detail；
- scroll/focus restoration。

### M12.3 可访问性

- axe：0 critical/serious；
- 完整 keyboard journeys；
- focus order/return；
- 200% zoom；
- Windows high contrast/Narrator；
- iOS VoiceOver；
- reduced motion；
- graph accessible index；
- CJK 长文本。

### M12.4 性能与包体

- route chunk report；
- normal route 不加载 Cytoscape/Omnigent；
- Tree/Table/Graph stress；
- cold/warm load；
- interaction latency；
- memory；
- iOS/Windows cold start；
- 无未解释的 >500kB minified chunk；
- 所有超预算项有拆包或接受记录。

### M12.5 安全与供应链

- CSP/CORS/CSRF/OAuth/cookie；
- dependency audit；
- SBOM；
- licenses/third-party notices；
- secret scan；
- file/download boundary；
- Tauri permissions；
- Capacitor plugins；
- PatternFly patch/minor upgrade rehearsal。

### M12.6 发布和回退演练

在不改变正式 DNS 的情况下演练：

```text
Next build → candidate artifact → canonical-host staging override
→ smoke → fail simulation → previous artifact rollback
```

确认数据库不需要回滚。

### M12.7 Founder 验收旅程

至少完成：

1. Today 分诊；
2. Project Gap→Intent→Task→Attempt→Session；
3. Assistant chat/automation；
4. Team/Infra/System diagnosis；
5. Knowledge/Files reader；
6. Browser、iOS、Windows 各自核心路径。

## 交付物

- closed migration matrix；
- parity report；
- a11y/performance/security reports；
- SBOM/license notice；
- final ADR；
- cutover/rollback runbook；
- Founder acceptance record。

## 正式切换硬门

- `unknown` Surface/Action = 0；
- P0/P1 缺陷 = 0；
- stable route direct/refresh/back = 100% 通过；
-核心写旅程 = 100% 通过；
- axe critical/serious = 0；
- Browser/iOS/Windows 各自接受；
- rollback 演练通过；
- Founder 明确批准域名切换。

---

# Milestone 13：正式域名切换与 Legacy 退役

## 目标

将 `oc.enjoyapier.cloud` 切换到 Next，保留可恢复的短期 Legacy，最后完成退役。

## 实施步骤

### M13.1 切换准备

- Legacy 冻结大功能；
- 完成最终备份和 build artifact 保存；
- 降低 DNS/CDN 缓存窗口；
-确认 `oc-legacy.enjoyapier.cloud` DNS、HTTPS、登录和 proxy；
-保存当前 reverse-proxy/DNS 配置；
-锁定 Next candidate revision。

### M13.2 部署 Legacy 回退入口

先让：

```text
https://oc-legacy.enjoyapier.cloud/
```

完整承载旧前端并完成登录、API、deep link smoke。它只用于回退，不再新增业务能力。

### M13.3 切换 canonical origin

将 Next candidate 部署到：

```text
https://oc.enjoyapier.cloud/
```

保留所有 query URL，不做首页式丢参重定向。

### M13.4 处理 `oc-next`

初期保持 preview/release channel；稳定后选择：

- 重定向到 canonical origin，并保留 path/query/hash；或
- 继续作为下一版本 preview channel。

### M13.5 切换后验证

- 六入口；
- API/auth/WebSocket；
- Project 执行旅程；
- Assistant streaming；
- Omnigent；
- file/download；
- mobile/Windows deep link；
- logs/error rate；
- cache/version。

### M13.6 回退条件

出现以下任一项立即将 `oc` 静态 origin 切回 Legacy artifact：

- 无法登录；
- 核心写操作错误或重复执行；
- Project→Attempt→Session 中断；
- 全局 deep link 大面积失效；
- Omnigent 无法进入；
- 数据或 Authority 表达错误；
- 无法在可接受时间内现场修复的 P0/P1。

回退只切静态前端和 origin，不回滚数据库。

### M13.7 Legacy 退役

在完成既定观察和完整自用周期后：

1. 移除 canonical 页面中的 Legacy link；
2. 将 `surfaces.yaml` 全部标为 `retired-legacy`；
3. 删除旧部署自动发布；
4. 删除 Legacy-only secrets/proxy/CSP allowlist；
5. 删除 `cockpit/web` 未被其他构建依赖的 UI 代码；
6. 收割仍需保留的 Contract/test/fixtures；
7. 更新 design canon 为 Next 现状；
8. 归档迁移证据；
9. 最后下线 `oc-legacy`。

## 交付物

- canonical Next deployment；
- Legacy rollback deployment；
- cutover receipt；
- rollback/acceptance record；
- legacy retirement report；
-更新后的当前设计文档。

## 完成门槛

- `oc.enjoyapier.cloud` 稳定运行 Next；
- 所有稳定 deep link 保持；
- 不再有日常任务依赖 Legacy；
- Legacy-only 前端依赖和 CSS 已删除或有明确保留理由；
- 当前 design canon 与实际代码、部署一致。

---

## 7. 跨 Milestone Definition of Done

一个 Surface 只有同时满足下列条件才能标记 `complete`：

### 7.1 业务

- read/write 行为与 Contract 一致；
- Authority 和 truth source 可见；
- 不可用事实显示 unknown/unavailable，不伪造默认值；
- action receipt、retry、cancel、error 有明确结果；
- 不复制外部 Provider 私有状态。

### 7.2 URL 与恢复

- direct link；
- canonical URL；
- refresh；
- Back/Forward；
- detail open/close；
- scroll restoration；
- focus return；
- Legacy/Next origin switch。

### 7.3 状态

- loading；
- empty；
- error；
- permission denied；
- partial；
- unavailable；
- stale；
- long CJK；
- large dataset。

### 7.4 平台

- 1440 desktop；
- 1024 laptop；
- 390 mobile Web；
- keyboard；
- reduced motion；
- 200% zoom；
- iOS/Windows 在对应容器 Milestone 回填。

### 7.5 工程

- TypeScript/lint/build；
- Storybook fixture；
- Playwright core journey；
- axe 0 critical/serious；
- no console error；
- route chunk/lazy-loading 检查；
- UI boundary 检查；
- architecture boundary、public API 和 circular dependency 检查；
- state ownership 检查：没有 Query/URL/domain/form 数据的 Zustand 镜像；
- 新模块符合标准目录模板，未新增无 owner 的通用垃圾目录；
- evidence link 登记到 `surfaces.yaml`。

---

## 8. 状态、数据与写操作规则

### 8.1 状态唯一所有权

| 状态类别 | 唯一 owner | 典型例子 | 明确不放入 |
|---|---|---|---|
| 可分享/刷新/Back 恢复 | URL + route codec | 当前 Surface、对象、material、detail、稳定 filter | Zustand、组件 local state |
| 服务端事实与请求生命周期 | TanStack Query | Project、Task、health、loading/error/stale、mutation receipt | Zustand、手写 module cache |
| 组件局部交互 | React local state/reducer | 单个 popover、局部 draft、hover、未提交展开 | app store |
| 跨组件 Shell 会话 | Zustand `app-session` | command palette、全局 app overlay、Shell 临时呈现 | URL、Query data |
| 用户显示偏好 | Zustand `preferences` + versioned persist | theme、density、context nav collapsed | 业务选择、权限、服务端事实 |
| Workspace UI 会话 | scoped Zustand `workspace-ui` | tree expanded、pane size、非语义布局 | 当前对象/material、业务流程 |
| 表单 | 表单所属组件/Surface；复杂时独立 form adapter | 未提交字段、校验、dirty/touched | 全局 Zustand、TanStack Query cache |
| 业务流程 | 后端状态或 `frontend-core` pure state machine | Task/Attempt lifecycle、approval、run/cancel | UI store |
| 权限与身份 | 后端 Contract/Authority + session/query provider | principal、ACL、capability | localStorage/Zustand |
| 平台能力 | Platform Bridge | safe area、file picker、notification capability | UA 判断、业务 store |

特别说明：

- “侧边栏当前选中了哪个业务对象”属于 URL；“侧边栏折叠还是展开”属于 `preferences`；
- “某棵树展开了哪些节点”属于 scoped `workspace-ui`；选中节点若改变正在看的对象，仍属于 URL；
- “某个弹窗是否打开”默认属于局部 React state；只有可由全局 Shell 触发的命令面板/应用级 overlay 才属于 `app-session`；
- dark/light、density 是客户端偏好，可以持久化；身份、ACL、运行状态绝不因“读取方便”而持久化；
- 同一字段只能有一个可写 owner。其他层通过 selector/adapter 消费，不做双向同步。

### 8.2 选择决策顺序

新增状态时按顺序判断，命中即停止：

```text
需要复制链接、刷新或 Back/Forward 恢复？ → URL
来自后端或异步远端？                    → TanStack Query
是后端裁决的业务生命周期？              → 后端 / frontend-core state machine
只在一个组件树内使用？                  → React local state/reducer
是未提交表单？                          → form owner
跨组件且只是 UI 会话/偏好？              → 有界 Zustand store
来自操作系统/容器？                      → Platform Bridge
仍无法归类？                            → 停止编码，先补 ownership decision
```

### 8.3 Zustand 实施红线

1. 不建立 `useAppStore` 包含整个应用的单体 store；
2. store 按 app session、preferences、workspace scope 切分，不按“随手好找”切分；
3. 业务 Surface 不得直接读写其他 Surface 的 store slice；
4. persist 必须使用字段白名单、版本和迁移；禁止整仓序列化；
5. 不存放 token、cookie、credential、ACL、PII 或服务端响应；
6. 不用 `getState()` 绕开 React 数据流完成正常渲染；只允许 bridge/command 等明确的非 React 边界；
7. 不把 Zustand action 当 API/domain command；业务写入仍通过 commands + mutation；
8. Devtools 仅在开发环境启用，持久化异常必须可一键 reset。

### 8.4 写操作规则

1. Next 和 Legacy 调用同一 API；
2. 不建立 Next-only write model；
3. 高影响动作保留确认、幂等、CAS、审计语义；
4. mutation 成功后按 query registry 失效，不手工拼第二份事实；
5. 一个 Surface 标记 `default-next` 后，新功能只进入 Next，Legacy 对应面冻结；
6. 同一动作不得在两个前端以不同业务名称和状态机长期存在。

---

## 9. 测试矩阵

| 层 | 工具/方法 | 证明什么 |
|---|---|---|
| Pure contract | TypeScript tests/golden fixtures | URL、payload、state machine 不漂移 |
| UI boundary | Oxlint + custom script | Surface 不绕过 Floorplan/Platform Bridge |
| Components | Storybook | 状态、响应式、中文、主题 |
| Automated a11y | axe/Storybook addon | 常见结构、name、contrast 问题 |
| Route/E2E | Playwright | deep link、Back、refresh、跨模块旅程 |
| Visual | Playwright screenshots | Shell/Floorplan/viewport 回归 |
| Browser manual | keyboard/reduced motion/zoom | 自动工具覆盖不到的交互 |
| iOS | 真机 + VoiceOver | safe area、keyboard、link、bridge |
| Windows | Tauri build + Narrator/high contrast | WebView2、DPI、文件、协议、签名 |
| Provider | Omnigent real journey | 登录、焦点、Terminal、Files、download |

关键 E2E 至少包含：

```text
Today triage
Assistant session
Automation job/run
Space Goal/Project navigation
Project four materials
Task → Attempt → Session → Omnigent → Back
Team four lenses
Infra four axes
Knowledge/Notebook reader
System Connections/Files/Health/Architecture
Legacy ↔ Next same-route switch
```

---

## 10. 包体与性能纪律

1. 每个大 Surface route-level lazy load；
2. Cytoscape、Omnigent adapter、editor/provider SDK 不进普通首屏；
3. 每个 Milestone 保存 Vite gzip report，与上一 Milestone 比较；
4. 出现 >500kB minified chunk 必须解释、拆分或接受，不忽略 warning；
5. Tree/Table/Graph 使用真实压力 fixture，不只测四行数据；
6. 不以 localhost 单次 load time 作为产品 SLA；
7. Browser、iOS、Windows 分别记录 cold/warm load 和交互延迟；
8. PatternFly base CSS/font 进入专项按需评估；
9. 完成 M12 前设置最终预算，依据真实 Next 基线而不是拍脑袋数值。

---

## 11. 文档与证据维护

### 每个 Milestone 更新

- 本计划的 implementation state；
- `surfaces.yaml`；
- Storybook/E2E evidence；
- bundle report；
- known gaps；
- Founder acceptance note。

### 达到决策级变化时

- 选择/放弃 PatternFly、Capacitor、Tauri 或 Native Renderer：更新 ADR；
- 现有 IA、Authority、Platform ownership 变化：先更新 RFC/ADR，再实施；
- 只是 Surface 顺序和 material 启用时间变化：更新本计划和 matrix，不新建 ADR。

### 迁移完成后

研究报告保留为研究证据；本计划归档；当前事实写回 `docs/design/30-interfaces`、`40-runtime`、`50-delivery`、
`80-verification` 对应 canon。

---

## 12. 立即开始顺序

当前 `oc-next.enjoyapier.cloud` 已建立，因此下一步不再讨论域名选择，直接执行：

1. 完成 M0 Surface/Action/Route 矩阵；
2. 创建 `cockpit/web-next` 和独立 lockfile；
3. 安装并锁定 React/PatternFly/Query/Zustand/Vite/测试依赖；
4. 部署最小 Next 探针到新域名；
5. 验证 HTTPS、SPA fallback、API/auth/WebSocket/Omnigent proxy；
6. 创建 `frontend-core`、route codec、Surface Manifest 与有界客户端 state stores；
7. 实现 tokens、F0–F10 和 Storybook；
8. 实现 Next Shell；
9. 进入 M5 Space + Project 核心闭环；
10. 每完成一个 Milestone 就部署并由 Founder 真实使用，不等待全站完成。

本计划的第一个真正产品检查点不是“所有基础组件完成”，而是 M5：Founder 能在 Next 中完成一次真实
Project → Task → Attempt → Session 工作闭环。若 M5 的使用体验不满足要求，应先调整 Shell/Floorplan/Project，
再扩展其余 Surface，避免把错误结构复制到全站。
