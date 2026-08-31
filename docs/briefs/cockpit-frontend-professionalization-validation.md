---
doc: validation-report
title: "Cockpit 全站前端专业化迁移验证报告"
status: passed
owner: cockpit
baseline: "master@9c0b3440"
decision: "A+B"
date: "2026-08-31"
related:
  - cockpit-frontend-architecture-rfc
  - cockpit-frontend-professionalization-implementation-plan
---

# Cockpit 全站前端专业化迁移验证报告

## 1. 结论

本轮迁移覆盖 Cockpit 全部 16 个一级/二级页面面、空间对象页和关键 Overlay/Tree/Graph/Workbench 交互。实现只重建前端表达与交互中层，没有调整导航及子 Tab 的信息结构，没有修改 URL、Contract、Authority、ACL、数据归属或后端业务逻辑。

正式路线为：保留 React 19、Vite、Tailwind、TanStack Query、Lucide 与 Cytoscape；新增 React Aria Components 行为原语层、Cockpit Design System、Storybook 隔离评审面、UI import boundary、Playwright 结构/键盘回归、96 面视觉基线与 axe 自动扫描。

## 2. 冻结边界核验

| 边界 | 结果 | 证据 |
|---|---|---|
| 6 个一级入口 | 保持 | Today / Assistant / Workbench / Space / Knowledge / System 的 route ownership 未改变 |
| 既有二级 Tab | 保持名称、顺序、归属和 URL | `PageTabs` 只承接表达与键盘行为，仍调用既有 `useParam` / `patchCurrentParams` |
| Deep-link / Back / Forward | 保持 | cross-module、runtime、system、ui-actions E2E 全绿 |
| Browser → Panel → OC App | 保持 | 本次 diff 未修改 Panel、Contract 或 OC App |
| Authority / ACL / 写入裁决 | 保持 | 表单和动作继续调用原 API adapter；没有新增前端权限推断 |
| Omnigent 所有权 | 保持 | Workbench 继续浏览器直连；Terminal、Files、Session、Transcript 不复制进 Cockpit |

## 3. 架构落地

### 3.1 工程中层

- `src/ui` 是业务页面使用的唯一 UI boundary；脚本禁止业务域直接 import `react-aria-components`；
- Foundations 收敛语义色、surface、line、control height、radius、spacing、motion、density 与响应式规则；
- Primitives：Button、Field/SearchField、PageTabs、Segment、Dialog/Drawer、Status、NavigationTree；
- Patterns：PageScaffold、PageHeader、PageTabs、PageToolbar、SectionHeader、SurfaceHeader；
- States：Loading、Empty、Error、Success；
- Storybook 展示 foundations、primitives、page pattern、Tree 与 Dialog，并启用 addon-a11y；
- `capture:ui` 生成 16 × 3 × 2 视觉基线，`audit:a11y` 执行 16 × 2 axe 扫描。

### 3.2 页面层级

所有页面使用同一阅读顺序：

```text
Global command / observation
→ 一级导航
→ Page identity（eyebrow / H1 / description / primary action）
→ 全宽二级 PageTabs
→ section identity / toolbar
→ content surface / detail / state
```

二级导航不再缩在标题右上角。Tab、模式 Segment、筛选 Filter 的语义和视觉已分开。

### 3.3 复杂工作面

- Tree：统一 expanded / selected / focused 状态，支持方向键、深链选中、搜索祖先与持久化；Team 首次进入只展开域，不再一次展开几十个 Role；
- Graph：Cytoscape 继续负责能力全景，DOM 键盘节点索引和详情作为可访问替代路径；
- Workbench：使用独立的沉浸式高度与边界状态，保留 iframe sandbox、公共 origin、独立打开与 Session deep-link；
- Overlay：Command Palette、Create/Intent Composer、Cron Form/Detail 全部使用统一 focus trap、Escape、dismiss 和 focus return；
- Reader：Knowledge/Notebook 保持双栏独立滚动，移动端降级为单栏；
- Desk：breadcrumb 使用导航语义，搜索、模式、动作和空/错状态统一。

## 4. 全页面覆盖

| 页面面 | 迁移结果 |
|---|---|
| Today | PageScaffold、摘要、Attention、模式与筛选、Empty/Failure 状态统一 |
| Assistant / Chat | PageScaffold + 全宽 Tabs，对话工作面保持原 Session/streaming 合同 |
| Assistant / Automation | 列表、表单与 Drawer 统一层级和 Overlay |
| Assistant / Capabilities | Section/Surface header 与状态表达统一 |
| Workbench / Runtime Center | 标题、工具栏、表单、资源表和 deep-link 统一 |
| Workbench / Execution | Embedded Workbench、登录提示、状态、独立打开和移动画布统一 |
| Space / Goals | 域标题、层级、关系、对象状态统一 |
| Space / Projects | 全宽 Tabs、维度/搜索工具栏、对象工作区 4 Tabs 统一 |
| Space / Team | 全宽 lens、能力图工具栏、搜索、layer、Role tree 和详情统一 |
| Space / Infra | 4 视角、查询、集合/详情和关系导航统一 |
| Knowledge / Memory | PageScaffold、Tabs、索引、空/错状态统一 |
| Knowledge / Notebook | Reader 层级与响应式统一 |
| System / Connections | PageScaffold、Tabs、设置 section 统一 |
| System / Files | Desk browser、breadcrumb、toolbar、搜索与动作统一 |
| System / Health | source list/detail、StorageHealth 状态统一 |
| System / Map | MCP 命令面升级为 PageTabs，Role tree/detail 统一 |

## 5. 自动化验证

### 5.1 构建与静态门禁

- `npm run lint`：通过；
- `npm run check:ui-boundary`：通过；
- `npm run build`：通过；
- `npm run build:storybook`：通过；
- npm audit：0 vulnerabilities。

### 5.2 浏览器回归

- 第一批：38/38；
- 第二批：42/42；
- 合计：80/80；
- 新增门禁：Tree 方向键、Dialog focus trap/Escape/focus return、PageTabs 方向键与 URL 状态；
- 既有门禁继续覆盖 1512/1280/1100/1024/981/980/979/916/768/480/390px、跨模块 deep-link、Task、Runtime、Team、System、Desk、Notebook 与 UI Action。

### 5.3 视觉与无障碍

- 正式视觉矩阵：16 页面面 × 3 viewport × Light/Dark = 96 张；
- viewport：1440×960、1024×820、390×844；
- axe：16 页面面 × Light/Dark = 32 次；
- 键盘：一级导航、PageTabs、Tree、Dialog；
- 移动触控：底栏和主内容可见操作不小于 44px；
- reduced motion：Foundations 在系统偏好下关闭非必要动画；
- 视觉证据目录：`output/playwright/cockpit-production-migration/final-baseline/`。

## 6. 删除与收敛

- 删除手写 `useModalFocus`；
- 删除旧 create overlay/dialog、Cron board/history drawer、page head/title、segment、lensbar、drawer head/body 样式；
- 删除旧 ResourceTree 手写层级 DOM 与对应 CSS；
- 业务域禁止新增 React Aria 直连；
- 保留仍承载域内密集控件的 `oc-*` 样式，作为迁移期的产品 CSS，不再承担 Page/Tabs/Dialog/Tree 架构职责。

## 7. 性能与包体

React Aria 和统一 UI boundary 增加共享交互运行时；路由级 lazy chunk 仍保留，Cytoscape 继续独立拆包，Storybook 运行时不进入生产 bundle。

| 产物 | 迁移前 raw / gzip | 迁移后 raw / gzip | 说明 |
|---|---:|---:|---|
| CSS | 73.26 / 14.69 kB | 84.40 / 16.96 kB | +11.14 / +2.27 kB；包含 Foundations、Primitives、Patterns、Tree 与 Overlay |
| entry index | 298.78 / 93.64 kB | 289.94 / 91.78 kB | -8.84 / -1.86 kB |
| Map route | 124.85 / 34.13 kB | 121.13 / 33.95 kB | -3.72 / -0.18 kB |
| shared UI / url | — | 229.49 / 69.32 kB | React Aria 与共享 UI runtime 的明确成本，供 lazy routes 复用 |
| Cytoscape | 435.28 / 137.88 kB | 435.28 / 137.88 kB | 图谱引擎保持独立且无增长 |

生产构建没有把 Storybook 的 axe/manager chunk 带入应用；Storybook 自身的大 chunk 只存在于隔离评审产物。

## 8. 已知外部边界

真实 Omnigent 的认证、WebSocket 和 Terminal 内容必须在真实 Provider 环境验收；本地门禁验证宿主 origin、安全 URL、sandbox、Session deep-link、画布尺寸和 fallback，不伪造 Provider 内部能力。这不是待修改的信息结构或 Cockpit Authority 问题。

## 9. 回滚

迁移基线为 `master@9c0b3440`。本轮没有数据迁移、schema 或后端变更；若需要回滚，可按 UI boundary / page slice 回退，无需数据恢复。旧代码没有被覆盖式删除用户数据。

## 10. 最终门禁结果

- production lint / UI boundary / TypeScript / Vite build：通过；
- Storybook static build：通过；
- Playwright：80/80；
- axe rich dataset：32/32 combinations，0 violations；
- visual rich dataset：96/96 baselines，并人工抽查 Today、Assistant、Workbench、Team、Knowledge、System 和 mobile；
- npm audit：0 vulnerabilities；
- `git diff --check`：通过；
- 需要 Founder 追加裁决的边界变化：无。
