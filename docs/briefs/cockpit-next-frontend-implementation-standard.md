---
doc: implementation-standard
title: "Cockpit Next 前端分层、模块与状态管理实施标准"
status: approved-for-next-build
owner: cockpit
created: "2026-09-01"
applies_to:
  - cockpit/frontend-core
  - cockpit/web-next
  - cockpit/ios-next
  - cockpit/windows-next
related:
  - cockpit-next-full-frontend-migration-execution-plan.md
  - cockpit-ui-cross-platform-architecture-rfc-draft.md
  - ../design/30-interfaces/cockpit-floorplan-system-v1.md
---

# Cockpit Next 前端分层、模块与状态管理实施标准

## 1. 标准结论

Cockpit Next 按企业级长期维护标准从零组织代码，不沿用 Legacy 的“页面组件集中放进一个 components 目录”模式。

本标准固定三件事：

1. 代码按稳定层级和产品 Surface 垂直分模块；
2. 模块只能通过公开 API 依赖，依赖方向由 CI 强制；
3. 每一类状态只有一个 owner：TanStack Query 管服务端状态，Zustand 只管有界的跨组件客户端 UI 状态。

Zustand 属于横向应用基础设施，不属于 L1 Renderer。采用 Zustand 5 的理由是它足够轻、可使用 vanilla store，便于
按 Shell/workspace 创建独立实例；采用它并不意味着把 React state、URL 或 Query cache 全部集中到一个 store。

## 2. 技术分层

```text
L5  Product semantics       Cockpit concepts / Contract / Authority
L4  Surface architecture    Surface Manifest / F0–F10 Floorplans
L3  Enterprise UI           PatternFly public API / Cockpit patterns
L2  Styling                 Semantic tokens / theme mapping / CSS layers
L1  Renderer                React 19 / React DOM
L0  Runtime                 Browser / WebView2 / WKWebView

A   Application infra       URL / TanStack Query / Zustand / API adapters / forms
B   Interaction quality     a11y / focus / keyboard / responsive behavior
C   Delivery governance     TypeScript / lint / tests / Storybook / Playwright / boundaries
```

横向 A/B/C 贯穿 L0–L5。TanStack Query 和 Zustand 都属于 A，不能用其中任何一个替代 Floorplan、业务 Contract 或
权限边界。

## 3. 仓库和目录

```text
cockpit/
├── contract/                         # 现有 Panel/Web 共享 Contract
├── frontend-core/                    # DOM 无关的纯 TypeScript 内核
│   └── src/
│       ├── contract-adapters/
│       ├── domain/
│       ├── route-manifest/
│       ├── route-codec/
│       ├── error-taxonomy/
│       ├── design-tokens/
│       ├── test-fixtures/
│       └── test-scenarios/
├── web/                              # Legacy；迁移期间冻结新架构投入
├── web-next/
│   ├── src/
│   │   ├── app/
│   │   │   ├── bootstrap/
│   │   │   ├── providers/
│   │   │   ├── shell/
│   │   │   ├── errors/
│   │   │   └── index.ts
│   │   ├── routing/
│   │   │   ├── history.ts
│   │   │   ├── resolver.ts
│   │   │   ├── restoration.ts
│   │   │   └── index.ts
│   │   ├── query/
│   │   │   ├── client.ts
│   │   │   ├── keys.ts
│   │   │   ├── api-client.ts
│   │   │   ├── mutation-policy.ts
│   │   │   └── index.ts
│   │   ├── state/
│   │   │   ├── app-session/
│   │   │   ├── preferences/
│   │   │   ├── workspace-ui/
│   │   │   ├── persistence/
│   │   │   ├── ownership.ts
│   │   │   └── index.ts
│   │   ├── platform/
│   │   │   ├── contract.ts
│   │   │   ├── browser/
│   │   │   └── index.ts
│   │   ├── design/
│   │   │   ├── tokens/
│   │   │   ├── theme/
│   │   │   ├── styles/
│   │   │   └── index.ts
│   │   ├── ui/
│   │   │   ├── enterprise/
│   │   │   ├── patterns/
│   │   │   └── index.ts
│   │   ├── floorplans/
│   │   │   ├── registry/
│   │   │   ├── F0-shell/
│   │   │   ├── F1-attention-worklist/
│   │   │   ├── ...
│   │   │   ├── F10-system-map/
│   │   │   └── index.ts
│   │   ├── surfaces/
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
│   │   ├── legacy-bridge/
│   │   └── test/
│   ├── storybook/
│   ├── e2e/
│   ├── scripts/
│   └── public/
├── ios-next/                         # Capacitor 容器和 iOS bridge
└── windows-next/                     # Tauri 容器和 Windows bridge
```

### 3.1 顶层目录职责

| 目录 | 可以拥有 | 不可以拥有 |
|---|---|---|
| `app` | composition root、Provider 顺序、Shell、启动/全局错误边界 | 业务查询细节、Surface 专属 UI |
| `routing` | history、route adapter、resolver、恢复 | 业务事实、组件样式 |
| `query` | QueryClient、keys、API adapter、mutation policy | UI 会话、业务流程副本 |
| `state` | 跨组件 UI 会话和用户显示偏好 | Query data、URL、ACL、表单、业务 lifecycle |
| `platform` | 能力合同及 Browser/容器实现 | UA 分支散落到业务模块 |
| `design` | token、theme、CSS layer | 业务对象状态 |
| `ui/enterprise` | PatternFly adapter 和通用企业组件 | Project/Task 等业务知识 |
| `ui/patterns` | Context Trace、Evidence Footer 等 Cockpit 模式 | API 调用、业务路由选择 |
| `floorplans` | slot、响应式结构、通用恢复 contract | 获取业务数据、业务 action |
| `surfaces` | 垂直业务用例、query options、commands、业务 UI | 全局 Shell、平台 API、跨模块私有导入 |
| `legacy-bridge` | 新旧 origin 转换和兼容提示 | Legacy 组件和 CSS |

## 4. 依赖方向

允许的主要方向：

```text
app
 ├─→ routing / query / state / platform
 └─→ surfaces
       ├─→ floorplans
       ├─→ ui/patterns
       ├─→ query / routing / platform
       └─→ frontend-core / contract

floorplans → ui/patterns → ui/enterprise → PatternFly public API
routing/query/state/platform/design → frontend-core where needed
frontend-core → contract
```

禁止：

- `frontend-core` 导入 React、DOM、PatternFly、Zustand、Capacitor 或 Tauri；
- `floorplans`、`ui`、基础设施层反向导入 `surfaces`；
- 一个 Surface deep import 另一个 Surface 的文件；
- `surfaces` 直接导入 PatternFly；
- 业务代码直接访问 `window.__TAURI__`、Capacitor plugin、UA 或原生全局对象；
- Next 导入 `cockpit/web` 的组件、CSS、hook 或 store；
- 使用相对路径越过模块根，例如 `../../../other-surface/internal-file`。

依赖共享业务 UI 时，先判断它是否真的不含业务知识。是则下沉 `ui/patterns`；否则由上层 `app` 组合，不把两个 Surface
耦合在一起。

## 5. Surface 模块标准

```text
surfaces/space/projects/
├── index.ts
├── projects.surface.ts
├── projects.queries.ts
├── projects.commands.ts
├── projects.selectors.ts
├── model.ts
├── ui/
│   ├── ProjectsIndex.tsx
│   ├── ProjectOverview.tsx
│   └── ProjectTasks.tsx
├── __fixtures__/
│   └── projects.fixture.ts
├── __tests__/
│   ├── projects.selectors.test.ts
│   └── projects.commands.test.ts
└── projects.stories.tsx
```

规则：

1. `index.ts` 是唯一公开 API；默认不导出内部 UI 组件；
2. `*.surface.ts` 注册 surface ID、route contract、Floorplan 和 lazy entry；
3. `*.queries.ts` 只声明 typed query/mutation options，不包一层无意义的 `useXxx`；
4. `*.commands.ts` 编排用户用例，调用共享 API/Contract，不直接操作 Zustand；
5. `*.selectors.ts` 保持纯函数；跨 Web/iOS 有价值的派生下沉 `frontend-core/domain`；
6. `model.ts` 只描述该 Surface 的显示模型，不复制后端 DTO；
7. Surface 私有组件放自己的 `ui/`，不放根 `components/`；
8. fixture 和 unit tests 就近；端到端用户旅程统一放 `e2e/`。

禁止创建无明确 ownership 的根级 `components`、`hooks`、`helpers`、`utils`、`common`、`misc`。确实可复用的代码必须根据
语义进入 `frontend-core`、`query`、`routing`、`platform`、`ui` 或明确的 Surface。

## 6. 状态所有权

### 6.1 决策表

| 问题 | 归属 |
|---|---|
| 需要复制链接、刷新、Back/Forward 恢复吗？ | URL / route codec |
| 来自服务端或远端异步资源吗？ | TanStack Query |
| 是服务端裁决的业务生命周期吗？ | 后端 / `frontend-core` state machine |
| 只属于当前组件树吗？ | React `useState/useReducer` |
| 是尚未提交的表单吗？ | 表单所属 Surface/component |
| 是跨组件 UI 会话或显示偏好吗？ | 有界 Zustand store |
| 来自 OS/WebView 能力吗？ | Platform Bridge |

### 6.2 Zustand store 切分

```text
state/
├── app-session/
│   ├── app-session.store.ts         # 非持久化
│   ├── app-session.selectors.ts
│   └── index.ts
├── preferences/
│   ├── preferences.store.ts         # 版本化持久化
│   ├── preferences.migrations.ts
│   ├── preferences.selectors.ts
│   └── index.ts
├── workspace-ui/
│   ├── workspace-ui.store.ts        # createStore factory，每 workspace 独立实例
│   ├── WorkspaceUiProvider.tsx
│   ├── workspace-ui.selectors.ts
│   └── index.ts
├── persistence/
│   ├── storage.ts                    # Browser/Capacitor/Tauri storage adapter
│   └── namespace.ts
├── ownership.ts
└── index.ts
```

三类 store：

| Store | 生命周期 | 允许字段 | 禁止字段 |
|---|---|---|---|
| `app-session` | 当前应用会话 | command palette、全局 app overlay、Shell 临时状态 | modal 私有状态、server data、route |
| `preferences` | 跨会话 | theme、density、context nav collapsed、显式用户偏好 | principal、ACL、业务选择、敏感数据 |
| `workspace-ui` | workspace 实例 | tree expanded、pane size、非语义布局会话 | 当前对象/material、Task 状态、API response |

推荐 store 形态：

```ts
type WorkspaceUiState = {
  expandedNodeIds: ReadonlySet<string>;
  detailPaneSize: number;
};

type WorkspaceUiActions = {
  setNodeExpanded(id: string, expanded: boolean): void;
  setDetailPaneSize(size: number): void;
  reset(): void;
};

export type WorkspaceUiStore = WorkspaceUiState & WorkspaceUiActions;

export const createWorkspaceUiStore = (initial?: Partial<WorkspaceUiState>) =>
  createStore<WorkspaceUiStore>()((set) => ({
    expandedNodeIds: initial?.expandedNodeIds ?? new Set(),
    detailPaneSize: initial?.detailPaneSize ?? 420,
    setNodeExpanded: (id, expanded) => set((state) => {
      const next = new Set(state.expandedNodeIds);
      if (expanded) next.add(id); else next.delete(id);
      return { expandedNodeIds: next };
    }),
    setDetailPaneSize: (size) => set({ detailPaneSize: size }),
    reset: () => set({ expandedNodeIds: new Set(), detailPaneSize: 420 }),
  }));
```

React 组件必须通过 selector 订阅最小字段。workspace store 用 Provider 注入实例，测试和多工作面不会共享一个隐式 singleton。

### 6.3 持久化标准

- 默认不持久化；只有 `preferences` 和经过批准的 workspace 字段可持久化；
- key 格式：`cockpit-next:<channel>:<principal-scope>:<store>:v<schema>`；
- 使用 `partialize` 或等价白名单，只序列化批准字段；
- 每个 persisted store 必须声明 `version`、`migrate`、hydration fallback 和 `reset`；
- principal 改变时清理 principal-scoped UI preference；不持久化 credential、token、ACL 或服务端响应；
- schema 不兼容且无安全迁移时，丢弃 UI preference，不能阻止应用启动；
- Capacitor/Tauri 若改用异步 storage，Shell 必须显式处理 hydration 状态。

### 6.4 常见例子的唯一答案

| 字段 | 正确位置 | 原因 |
|---|---|---|
| 当前 Project / Task / material | URL | 可分享、刷新和 Back 恢复 |
| Project/Task 详情 | TanStack Query | 服务端事实 |
| Query loading/error/stale | TanStack Query | 请求生命周期的一部分 |
| context nav 是否折叠 | `preferences` | 用户显示偏好 |
| resource tree expanded IDs | scoped `workspace-ui` | 非业务选择的工作面会话 |
| command palette 是否打开 | `app-session` | Shell 级跨组件 UI |
| Project editor 未提交标题 | Project form owner | 表单 draft |
| Task run/approval 状态 | 后端 + Query | 业务事实和 lifecycle |
| dark/light、density | `preferences` | 跨会话显示偏好 |
| safe area / native file picker | Platform Bridge | 平台能力 |

## 7. Query、URL、Store 的协作

```text
URL route
   ↓ decode
surface/object/material identity
   ↓ produces query options
TanStack Query ──→ server result
   ↓
pure selectors ──→ Surface view model
   ↓
Floorplan + UI

Zustand ──→ 仅补充 Shell/workspace 的显示会话
```

禁止 `useEffect` 将 Query result 或 URL params 同步进 Zustand。需要组合时，在 selector/view-model 层读取两个 owner 并派生。
mutation 只能通过 command/query mutation 发起；成功后按 key registry invalidate/update Query cache，不能同时写一份 Zustand 业务副本。

## 8. 命名和公开 API

- Surface ID：`space.projects.index`、`space.project.tasks`；
- query key：由 registry factory 创建，例如 `projectKeys.detail(id)`；
- route param：只从共享 codec 闭集导出；
- store：`*.store.ts`；selector：`*.selectors.ts`；migration：`*.migrations.ts`；
- React component 使用 PascalCase；非组件文件和目录使用 kebab-case；
- 禁止 `index.ts` 递归导出整个目录；只导出调用方需要的稳定 API；
- 不使用 default export，应用入口和 lazy route entry 除外；
- 公共类型随公开 API 导出，内部 props/type 不外泄。

## 9. CSS 和 UI 边界

CSS 固定层级：

```text
framework reset/base
→ cockpit semantic tokens
→ floorplan layout
→ cockpit pattern
→ surface-specific styles
```

- 只有 `ui/enterprise` 可以直接导入 PatternFly React；Floorplan 消费 `ui/enterprise` 公开 API；
- 业务 Surface 只消费 Cockpit UI/Floorplan；
- 只覆盖 PatternFly 官方公开 token/变量，不覆盖 hash/internal selector；
- Surface 样式必须局部化，不能新增全局颜色、z-index、spacing 或 radius；
- token 是唯一设计事实，dark/high-contrast 通过语义 token 切换。

## 10. 测试和证据就近原则

| 资产 | 位置 | 目的 |
|---|---|---|
| pure unit/contract test | 模块 `__tests__` | selector、codec、command、migration |
| fixture | 模块 `__fixtures__` 或 `frontend-core/test-fixtures` | 可复现业务状态 |
| Storybook | 模块同级 `*.stories.tsx` | responsive/state/a11y/visual |
| UI contract | `web-next/ui-contract` | route fixture、deep link、Back、布局与故障呈现 |
| system E2E | `web-next/e2e-system` | Cockpit Next 可见动作、真实产品链路、authority 与跨会话持久化 |
| architecture checks | `web-next/scripts` | import、public API、state ownership |
| migration evidence | `surfaces.yaml` 引用 | 每个支持状态有证据 |

Zustand 至少测试：initial state、action、selector、两个实例隔离、persist whitelist、version migration、损坏 storage fallback、
principal/channel namespace、reset 和 hydration。

## 11. CI 硬门

每次合并必须通过：

1. TypeScript strict build；
2. Oxlint；
3. architecture boundary：层级方向、禁用 deep import、禁用 Legacy/UI internal import；
4. state boundary：`surfaces` 不得创建随意全局 store，store 文件不得导入 query DTO/route state；
5. circular dependency 检查；
6. unit/contract/migration tests；
7. Storybook build + a11y；
8. Playwright smoke；
9. Vite bundle report；
10. `surfaces.yaml` schema 和 evidence path 校验。

允许暂时只有骨架的 M1，也必须把目录和 checker 先建立；后续代码不能靠“迁移完成后再整理”进入主线。

## 12. 代码评审清单

每个 PR/Milestone 至少回答：

- 新代码属于哪个稳定层或 Surface？
- import 是否只经过模块公开 API？
- 新状态的唯一 owner 是谁，为什么不是 URL/Query/local/form/bridge？
- 是否复制了 Contract、Authority、Query response 或 domain lifecycle？
- desktop/mobile 是否使用同一 Surface contract 和正确 Floorplan 变体？
- loading/empty/error/partial/unavailable/stale 是否有 fixture？
- direct URL、refresh、Back/Forward 和 focus restoration 是否有证据？
- 新增依赖是否按需 lazy load，并更新 lockfile/SBOM/bundle report？

若任一问题无法回答，不以“先放公共目录”“先放全局 store”临时绕过，先补 ownership 和架构决策。
