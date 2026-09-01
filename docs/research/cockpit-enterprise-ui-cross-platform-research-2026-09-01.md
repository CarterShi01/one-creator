---
doc: research-report
title: "Cockpit 企业 UI、Floorplan 与跨平台架构研究报告"
status: phase-1-complete-scenario-a-web-poc-complete
owner: cockpit
as_of: "2026-09-01"
source_brief: "../briefs/cockpit-enterprise-ui-framework-cross-platform-research-brief.md"
related:
  - ../design/30-interfaces/cockpit-floorplan-system-v1.md
  - ../briefs/cockpit-ui-cross-platform-architecture-rfc-draft.md
  - ../briefs/cockpit-next-full-frontend-migration-execution-plan.md
  - ../../experiments/cockpit-enterprise-ui-poc/evidence/scenario-a-web-validation.md
---

# Cockpit 企业 UI、Floorplan 与跨平台架构研究报告

> 本报告完成任务书的第一阶段研究与设计收敛，并完成第二阶段场景 A 的 Top 2 Web PoC；不修改
> `cockpit/web`，不安装生产依赖，不构成框架 ADR。版本、兼容和许可证核对日期为 2026-09-01；最终裁决
> 仍需要场景 B—F、iOS 真机和 Windows 构建证据。

## 0. 执行摘要

### 0.1 当前最可信的判断

Cockpit 的最大缺口确实在 L4，但不能只补一份页面模板文档。需要同时建立：

1. 一套能覆盖 Shell、Tree、Table、Drawer、Primary-detail 和复杂控制台的成熟 L3 实现系统；
2. 一套把 URL/Screen Graph 编译到页面家族的 L4 Floorplan Contract；
3. 少量 Cockpit 专属模式：Context Spine、Evidence Footer、Graph + Accessible Index、Embedded Workbench；
4. 一个不以 100% JSX 复用为目标的跨端共享边界。

进入同场景 PoC 的 Top 2 是；场景 A Web 子集已经验证通过：

- **方案 A：PatternFly 6.6.1 + Cockpit Floorplan Contract**。用 PatternFly 负责 React 企业控制台实现，
  用经 Cockpit 化的 Fiori 页面方法约束页面族；不在运行时混用 UI5 组件。
- **方案 B：SAP Fiori 方法 + UI5 Web Components for React 2.26.0（freestyle）**。直接验证最成熟的
  Object Page / List Report / Flexible Column Layout 体系；不采用依赖 OData 注解的 Fiori Elements。

当前 React Aria + Cockpit DS 保留为基准组。它仍是迁移成本最低、品牌自由度最高的路线，但现有证据已经证明，
单靠 primitives + PageScaffold 无法把 8—9 层路由约束成稳定页面语法。如果它要继续参赛，必须新增受测试的
`Surface Manifest → Floorplan` 编译层；否则不能与成熟 L4 体系等价计分。

### 0.2 两份独立结论

| 视角 | 最佳结论 | 原因 | 置信度 |
|---|---|---|---|
| 忽略当前实现的最佳终态 | P3 分层混合；Web/Windows 密集面用 React DOM，iOS 高频任务用原生语义 Renderer，Omnigent/Graph 保留受控 Web surface | 四端任务形态不同；DOM 企业组件无法直接复用于 Native/Flutter；强求单 Renderer 会把桌面或手机其中一端做差 | 合理推断，待真机 PoC |
| 考虑迁移的最佳路径 | Web 保留 React；Windows 先以 Tauri 2 承载同一 Web 应用；iOS v1 只包装已重排的 focused workflows，优先 Capacitor 8 验证，保留转向 Expo/RN 的边界 | 复用现有 Contract、URL、a11y 和 E2E；同时避免承诺把完整桌面控制台缩进手机 WebView | 合理推断，待容器 PoC |

两者不应被强行写成同一条路线。推荐的可逆路径是先验证 Web-first 容器，而目标架构按 P3 设计共享边界。

## 1. 冻结边界核验

本轮保留任务书第 3 节的全部冻结项：六个一级入口、空间四域、Project 四个对象 Tab、Team 四个 Lens、
System 四个 Tab、URL/Back/Forward、Contract/Authority/ACL、Browser → Panel → OC App，以及 Omnigent 所有权。

代码证据：

- 一级/遗留 route key 定义在 `cockpit/contract/surface.ts`；规范入口由 `cockpit/web/src/nav.ts` 组织。
- query-param URL 状态、遗留链接迁移和 push/replace 语义位于 `cockpit/web/src/url.ts`。
- Shell 只分发导航、资源 query 和 overlay，页面路由 ownership 位于 `cockpit/web/src/components/Shell.tsx`。
- Project 的 `概览 / 意图 / 记忆 / 任务` 位于 `cockpit/web/src/components/project/ProjectWorkspace.tsx`。
- `Task → Attempt/Session → Omnigent` 位于 `ProjectTasksTab.tsx`、`TaskExecutionPanel.tsx` 和
  `RuntimeWorkbench.tsx`；真实深链由 `task-sessions.spec.ts`、`runtime-workbench.spec.ts` 与
  `cross-module-navigation.spec.ts` 覆盖。
- 生产视觉脚本已经覆盖 Project 四 Tab、Team 四 Lens、Infra 四 Axis 等深层面，不能把“16 个页面面”误读为
  只有 16 个终端状态。

## 2. 经代码核对的 Screen Graph

### 2.1 全站 route graph

```text
Shell ?v=
├── home                                                今日
│   ├── act=all|decide|know|ignore                     行动性
│   ├── f=all|decision|brief|workflow|infra|cost       来源
│   ├── mode=list|queue                                阅读模式
│   └── msg=<id>                                       消息定位
├── assistant                                           助理
│   ├── assistant=chat
│   │   └── assistant_session=<id>                     会话
│   ├── assistant=automation
│   │   └── job=<id>                                   Job 详情/编辑
│   └── assistant=capabilities                         Capability/Skill/MCP/Plugin
├── workbench                                           工作台
│   ├── workbench=center
│   │   └── runtime_resource=<ref>                     Project/Runner/Hand/Agent/Host
│   └── workbench=execution
│       └── session=<provider-session-ref>             Omnigent Session
├── map                                                 空间
│   ├── kind=goals
│   │   ├── area=<slug>                                Area 展开
│   │   └── obj=area:<id>|goal:<id>                   对象页
│   ├── kind=projects
│   │   ├── dim=category|area & group=<key> & q=<q>   分组/搜索
│   │   └── obj=project:<slug>
│   │       ├── ptab=overview
│   │       ├── ptab=intent & intent=<ref>            Intent tree-detail
│   │       ├── ptab=memory & doc=<ref>               Project reader
│   │       └── ptab=work & task=<id>                 Board/DAG → Task
│   │           └── Attempt/Session → workbench/execution
│   ├── kind=team
│   │   ├── lens=panorama & q & team_layer & team_node
│   │   ├── lens=build
│   │   ├── lens=review
│   │   ├── lens=run
│   │   └── obj=role:<id>|team-resource:<id>
│   └── kind=infra
│       ├── axis=bucket|layer|gap|backing & q & bucket
│       └── obj=infra:<id>
├── memory                                              知识
│   ├── knowledge=memory & doc=<ref>
│   └── knowledge=notebook & note=<path>
└── onboarding                                          系统与设置
    ├── system=connections
    ├── system=files & desk_path=<path>
    ├── system=health & source=<name>
    └── system=map
        ├── role_surface=architecture|runtime
        └── role_ref=<ref>                             Role tree-detail
```

遗留 `v=act|cron|runtime|runtime-center|desk|storage|notebook` 会由 `useView()` 保持书签可用并迁移到规范父面。
新框架不能绕过这个兼容层。

### 2.2 最深路径及其状态所有者

| 深度 | 语义 | 当前 URL/状态 | 新体系应由谁管理 |
|---:|---|---|---|
| 1 | 产品 | `v=map` | Global shell route |
| 2 | 空间 | 固定一级入口 | Global shell selected item |
| 3 | 项目域 | `kind=projects` | Page navigation |
| 4 | Project | `obj=project:algorithm_practice` | Context selection + object route |
| 5 | 对象材料 | `ptab=work` | Object page local navigation |
| 6 | Task | `task=<id>` | Primary-detail selection route |
| 7 | Attempt | Task execution data | Object subregion state；稳定 ID 可深链时再进 URL |
| 8 | Session | `session=<ref>` | Workbench deep link |
| 9 | Omnigent | Provider 内部 route | Provider ownership；Cockpit 不复制 |
| 10 | Terminal/Files | Provider 内部 route | Omnigent ownership |

### 2.3 交互清单

候选 PoC 必须保留以下状态的差异，而不是只渲染 happy path：

- 导航：Global / Context / Page / Object / View switcher / Filter 六种语义；
- 选择：expanded、focused、selected、current route、bulk checked 分离；
- URL：push 用于真正进入/打开，replace 用于搜索和筛选；失效深链可清除但不伪装为空；
- 数据：loading、empty、partial、error、stale、permission、offline；
- Overlay：dialog、action drawer、route detail、full-screen mobile detail 的选择规则；
- 树：搜索保留祖先、键盘、异步子树、虚拟化、长标签、移动 drill-in；
- 表：排序、固定/隐藏列、行/批量操作、紧凑密度、局部横向滚动；
- 图：pan/zoom/select、DOM index、树/表等价入口、detail 不遮挡关键上下文；
- Reader：目录/索引、正文、代码块、独立滚动、滚动恢复、对象回链；
- Workbench：全高、iframe/WebView 状态、焦点边界、独立打开、认证和重连。

## 3. L0—L5 与横向轴审计

| 层/轴 | 已验证现状 | 真正缺口 | 研究判断 |
|---|---|---|---|
| L0 Web/TS/DOM | TS 6、DOM、query-param URL 已成熟 | iOS/Windows 平台 API 与生命周期边界未定义 | 不需要为解决 L4 重写 L0 |
| L1 Renderer | React 19.2.7；route lazy chunks | Native/Flutter Renderer 尚无业务证据 | Web/Windows 继续 React DOM；iOS 保留独立 Renderer seam |
| L2 样式 | Tailwind 4 + 3700 行级产品 CSS；已有 light/dark/density tokens | Token 可映射，但 page slot 与局部 selector 仍可漂移 | 换 CSS 工具无助于 L4；允许框架 CSS 接管受控层 |
| 行为原语 | React Aria 1.20 已承担 Tabs/Tree/Dialog 等 | 复杂 table/tree-grid、touch container 仍需验证 | 若采用完整 L3，不应双套 primitives 并存 |
| L3 | 自建 Button/Field/Tabs/Tree/Page 等边界已存在 | 覆盖广度、密集 table、shell/primary-detail 仍弱 | 需要成熟 L3 或显著扩建自有系统 |
| L4 | `PageScaffold → PageTabs → body`；六类模板文档 | 缺 route→floorplan 注册、对象层级槽位、主从/三栏、响应变体编译 | **最大缺口，假设成立** |
| L5 | 产品概念、Contract、对象关系和深链强 | 页面间表达未被页面家族强制 | L5 不重发明，只映射 |
| A 应用基础设施 | TanStack Query + URL helper + API contracts；客户端状态目前分散 | typed route manifest、scroll/focus restoration、Server/Client state ownership | TanStack Query 管 Server State；Zustand 5 只管跨组件 UI 会话/偏好；URL、表单、业务流程各自独立 |
| B 交互质量 | Playwright/axe、React Aria、移动断点 | 真机 touch、WebView keyboard、platform a11y | 进入容器 PoC |
| C 交付治理 | Storybook、96 baseline、UI import boundary | 多平台 token build、route/floorplan lint、升级策略 | 新增 Floorplan Registry 和平台契约测试 |

状态管理不属于 L1 Renderer 的附带细节，而属于横向 A 应用基础设施。最终选择必须同时固定以下互斥边界：

- URL：可分享、刷新、Back/Forward 恢复的 Surface、对象、material、detail 和稳定 filter；
- TanStack Query：服务端事实及 loading/error/stale/mutation 生命周期；
- React local state/reducer：单一组件树内的短暂交互和表单；
- Zustand 5：跨组件的 Shell/workspace UI 会话与显示偏好，拆成小 store；
- 后端/纯 state machine：Task、Attempt、approval、run/cancel 等业务生命周期；
- Platform Bridge：safe area、file、notification 等平台能力。

不得建立同时镜像 URL、Query data、ACL 和业务流程的单一全局 Zustand store。详细目录、store scope、持久化和 CI
规则见 [`cockpit-next-frontend-implementation-standard.md`](../briefs/cockpit-next-frontend-implementation-standard.md)。

## 4. iOS / Windows v1 能力假设

这是为了筛架构而设的可验证假设，不是产品承诺。

| 能力 | iOS v1 假设 | Windows v1 假设 | 状态 |
|---|---|---|---|
| 今日分诊 | 完整；通知深链直达消息 | 完整 | 必须 |
| 助理对话/批准 | 完整；流式、停止、错误恢复 | 完整 | 必须 |
| Automation | 浏览、启停、批准；复杂编辑可后置 | 完整 | 假设 |
| Goal/Project/Task | 触控友好的 list→detail→action；不压缩桌面树/板 | Web 功能对等 | 必须 |
| Team/Infra 图和密集表 | 列表/树等价入口；图为次级或 Web surface | 完整桌面能力 | 必须有语义等价，不要求像素等价 |
| Omnigent | 默认外部浏览器/受控 Web surface；不承诺手机终端编辑 | 完整嵌入 + 独立窗口 fallback | 必须验证 |
| 离线 | shell、最近只读数据、动作排队是否允许仍未知 | 非核心，网络恢复明确 | 未知 |
| 文件 | 选择/预览/分享；任意路径编辑未知 | 选择、下载、打开所在位置 | 部分必须 |
| 系统能力 | Universal Link、push、share、clipboard、safe area、dark | protocol link、clipboard、notification、签名、更新 | 必须 |
| 多窗口/后台 | 不需要多窗口；后台任务未知 | 主窗口 + Workbench pop-out 假设；tray/autorun 未知 | 未知 |

改道触发器：若 iOS v1 要求离线写、背景执行、原生通知动作、频繁本地文件操作，或 3 个以上高频流程在
WebView 真机测试中未达到任务成功率 95%，则从 Capacitor focused shell 转为 Expo/React Native 实现这些流程。

## 5. Stage 0 技术版图

### 5.1 2026-09-01 精确版本快照

版本、peer range、许可证取自官方 npm 包元数据；页面能力取自官方文档/仓库。

| 技术 | 版本 | React/核心兼容 | 许可证 | Stage 0 结论 |
|---|---:|---|---|---|
| PatternFly React Core | 6.6.1 | React 17/18/19 | MIT | 决赛 |
| Ant Design | 6.6.2 | React ≥18 | MIT | 深评对照 |
| Ant ProComponents | 2.8.10 | Ant 4/5；React ≥17 | MIT | 与 Ant 6 组合存在 peer 断层 |
| Carbon React | 1.115.0 | React 16—19 | Apache-2.0 | 对照 |
| MUI Material | 9.4.0 | React 17—19 | MIT | 对照 |
| MUI X | 9.12.0 | React 17—19 | MIT / commercial | 专项 Grid/Tree 对照 |
| Fluent UI React | 9.74.7 | React <20，含 19 | MIT（字体/图标另有条款） | 对照 |
| Elastic EUI | 120.0.0 | React 17/18；TS 4.5/5 | Elastic v2 / SSPL v1 | 硬门槛淘汰 |
| React Spectrum | 3.47.3 | 稳定 peer 未明确列 React 19 stable | Apache-2.0 | 对照 |
| React Spectrum 2 (`@react-spectrum/s2`) | 1.6.0 | React 19 range | Apache-2.0 | 对照；品牌/Floorplan 缺口 |
| UI5 Web Components React | 2.26.0 | React 18/19 | Apache-2.0 | 决赛 |
| Angular Material/CDK | 22.1.4 | Angular 22/23 | MIT | 淘汰：重建收益不足 |
| Capacitor | 8.5.1 | Web runtime | MIT | P1 iOS 容器候选 |
| Tauri API | 2.11.1 | 任意 Web frontend | MIT/Apache-2.0 | P1 Windows 首选容器 |
| Electron | 44.1.0 | Chromium/Node | MIT | Windows fallback |
| React Native | 0.87.1 | React 19.2.3 | MIT | P2/P3 iOS 候选 |
| React Native Windows | 0.84.0 | 固定 RN 0.84.1 | MIT | 当前版本不同步，P2 风险 |
| Expo | 57.0.18 | RN/Web | MIT | P3 iOS 候选 |
| Flutter | 3.44.7（官方文档） | Dart 自绘 Renderer | BSD-3-Clause | P2 对照 |

### 5.2 官方能力证据摘要

- [PatternFly Page](https://www.patternfly.org/components/page/) 编码了 masthead、多个 sidebar body、breadcrumb、
  subnav/tabs page section、filled/width-limited/sticky section；
  [Primary-detail](https://www.patternfly.org/patterns/primary-detail/design-guidelines/) 明确桌面双栏与手机单面 slide-in；
  [Tree view](https://www.patternfly.org/components/tree-view/) 有独立 expansion/selection、search、action、compact 变体。
- [SAP Fiori Floorplan Overview](https://experience.sap.com/fiori-design-web/floorplan-overview/) 区分 layout 与 floorplan；
  [When to Use Which Floorplan](https://experience.sap.com/fiori-design-web/when-to-use-which-floorplan/) 给出 Worklist、
  List Report、Object Page 的适用规则；[Flexible Column Layout](https://experience.sap.com/fiori-design-web/flexible-column-layout-web-component/)
  定义 list-detail-detail 与手机单栏行为。
- [Ant Layout](https://ant.design/components/layout/) 有响应式 Sider；
  [Navigation spec](https://ant.design/docs/spec/navigation/) 对深层 breadcrumb 建议显示少于 3 层、最多 5 层，
  这不能直接表达 Cockpit 全深度，必须额外设计 context trace。
- [Carbon Data Table](https://carbondesignsystem.com/components/data-table/usage/) 有五种密度、toolbar、expand、single/batch action；
  [Carbon Tree View](https://carbondesignsystem.com/components/tree-view/usage/) 和 UI Shell 可作为企业治理对照。
- [MUI X license](https://mui.com/x/introduction/licensing/) 明确 column pinning/resizing、advanced Tree drag-drop 等能力在
  Pro，商业授权按参与前端开发者数量；不能把 Pro 功能按 MIT 计分。
- [Fluent UI repo](https://github.com/microsoft/fluentui) 说明 Web v9、v8、Web Components 是不同项目；
  Fluent React Native 是关联生态，不表示 Web JSX 可直接复用。
- [EUI repo](https://github.com/elastic/eui) 明确其用于共享 Elastic branding，并采用 Elastic v2 / SSPL v1 双许可；
  再加上 React/TS peer 不满足当前基线，因此不进入评分。
- [React Spectrum 2](https://react-spectrum.adobe.com/) 官方承诺 touch、locale、reduced motion、高对比和响应式；
  但提供的是 Adobe signature design 与组件，不是 Cockpit 对象页/FCL 方法论。
- [Capacitor 8](https://capacitorjs.com/docs) 可放入现有 Web 项目并通过 Swift 插件访问 iOS 能力；
  [Tauri 2](https://v2.tauri.app/start/) 使用系统 WebView，支持 Vite、多平台插件和权限边界；
  [Tauri distribute](https://v2.tauri.app/distribute/) 有 Windows/iOS build、签名和商店路径。
- [Electron security](https://www.electronjs.org/docs/latest/tutorial/security) 要求 remote content 禁止 Node integration、
  启用 context isolation/sandbox、限制导航和新窗口；Omnigent 嵌入必须按独立 trust boundary 处理。
- [Expo Web](https://docs.expo.dev/workflow/web/) 明确 RN Web 最大化跨端复用，但 React DOM-only 组件不渲染到 Native；
  [Expo Linking](https://docs.expo.dev/linking/overview/) 覆盖 iOS Universal Links。
- [React Native Windows 0.84](https://microsoft.github.io/react-native-windows/docs/getting-started/) 已只使用 Fabric，
  并要求 Windows/Visual Studio 工具链；当前 npm 最新 RN 与 RNW 固定 RN 版本并不同步。
- [Flutter supported platforms](https://docs.flutter.dev/reference/supported-platforms) 正式覆盖 iOS、Windows 和 Web；
  这证明平台可达，不证明 Cockpit 的 Tree/Grid/Graph/Omnigent 生态成熟，也不抵消全量重建成本。

## 6. 硬门槛淘汰记录

| 路线/候选 | 结果 | 具体门槛 | 是否可重访 |
|---|---|---|---|
| Elastic EUI | 淘汰 | npm peer 仅 React 17/18、TS ≤5；双许可证和 Elastic branding 造成商业/复用不确定 | EUI 官方支持 React 19/TS6 且法务接受许可证时 |
| Angular + Material/CDK | 不进决赛 | 能重建 L1/A，但没有足以抵偿 React 全量重建的 Cockpit 专属 L4/Graph/Workbench 收益 | 出现 Angular 独有且被 PoC 证明的治理收益时 |
| Flutter 全端单 Renderer | 不进决赛 | DOM 企业框架、Cytoscape、现有 a11y/E2E/iframe 资产无法复用；复杂桌面生态和重建量未知 | 原生/离线成为第一优先，且 Flutter PoC 自建量显著更低时 |
| RN/Expo + RN Windows 单 Renderer | 不进决赛 | DOM L3 不复用；RNW 与 RN 最新版本不同步；Windows Tree/Grid/Graph 需要新生态 | RNW 版本对齐、Windows dense PoC 达标时 |
| Ant 6 + ProComponents 2 | 不能作为稳定组合 | ProComponents 2.8.10 peer 只覆盖 Ant 4/5 | 官方发布支持 Ant 6 的 ProComponents 后 |
| React Spectrum 2 | 不进决赛 | 组件/a11y 强，但 App Shell/Object Page/FCL 与复杂控制台模式缺口过大；Adobe 视觉身份强 | 官方补齐企业 Floorplan 或自建量低于 PatternFly 时 |
| Dashboard template / shadcn / Tailwind | 淘汰为独立答案 | 不能提供强制 L4、路由、平台 Renderer 和治理 | 只作为局部配方使用 |

## 7. 决赛组证据与缺口

### 7.1 A：PatternFly 6 + Cockpit Floorplan Contract

覆盖：Page/Masthead/Sidebar/Nav/Breadcrumb/Tabs、Primary-detail、Drawer、Tree、Table、Toolbar、Form、状态，
并提供 Topology、Log viewer、ChatBot 等扩展线索。React 19、MIT、Vite 均无结构性阻碍。

Cockpit 自建：

- Surface Manifest 与 route adapter；
- Context Spine 和全深度 trace；
- Object Workspace 的固定 slot 顺序；
- Reader、Board/DAG 的页面编排；
- Cytoscape accessible index；
- Omnigent trust-boundary wrapper；
- 手机 drill-in route 与 scroll/focus restoration。

主要反证：PatternFly 的 Page/Primary-detail 仍不是 Fiori 那样覆盖广泛的 Floorplan catalogue；如果 PoC 中 6 个场景
仍需各自自由拼装，方案 A 就没有真正解决 L4。

### 7.2 B：Fiori + UI5 Web Components React freestyle

覆盖：最成熟的 layout/floorplan/element 概念，Object Page、Worklist/List Report、Dynamic Page、Flexible Column
Layout、Shell、Tree/Table 等。React 19、Apache-2.0、Web Components 使渐进共存可行。

Cockpit 自建：

- 不使用 OData/Fiori Elements，保留现有 Contract 与 TanStack Query；
- Conversation、Graph、Board/DAG、Embedded Workbench；
- Fiori 视觉去 SAP 化的 token mapping；
- Cockpit 六入口 + Space Context Navigator；
- query-param URL 与 FCL column state 的 adapter。

主要反证：如果 freestyle 使用 UI5 后仍需要大量 CSS 覆盖才能成为 Cockpit，或者手机/中文/密度不满足，
则方法论优势无法抵销视觉与实现负担。

### 7.3 基准：React Aria + Cockpit DS + 新 Floorplan Compiler

覆盖：行为原语、品牌自由、当前 UI boundary、完整迁移资产。

必须新增：上述两方案中所有 L4 和复杂 L3 缺口。它的公平比较单位不是“保持现状”，而是一个明确计量自建代码量的
完整 compiler/registry 方案。

## 8. 100 分加权矩阵

原始分 0—5；加权分 = 原始分 / 5 × 权重。`V` 已由代码/官方资料验证，`O` 官方声明，`I` 合理推断，
`U` 未知。分数用于选择 PoC，不是最终 ADR。

| 候选 | IA/Floorplan 20 | 树图表 16 | 跨端 16 | 技术迁移 10 | a11y 10 | 主题/CJK 8 | 治理 13 | 许可 7 | 总分 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PatternFly 6 + Cockpit L4 | 4.2 / 16.8 O | 4.4 / 14.1 O | 3.2 / 10.2 I | 4.4 / 8.8 V | 4.4 / 8.8 O | 3.6 / 5.8 U | 4.7 / 12.2 O | 5.0 / 7.0 V | **83.7** |
| Fiori + UI5 WCR freestyle | 4.9 / 19.6 O | 4.1 / 13.1 O | 3.2 / 10.2 I | 3.7 / 7.4 V | 4.4 / 8.8 O | 3.0 / 4.8 U | 4.8 / 12.5 O | 5.0 / 7.0 V | **83.4** |
| Fluent UI v9 + Cockpit L4 | 2.8 / 11.2 I | 3.5 / 11.2 O | 3.5 / 11.2 I | 4.4 / 8.8 V | 4.5 / 9.0 O | 4.3 / 6.9 I | 4.7 / 12.2 O | 5.0 / 7.0 V | 77.5 |
| Carbon + Cockpit L4 | 3.0 / 12.0 I | 3.5 / 11.2 O | 3.2 / 10.2 I | 4.4 / 8.8 V | 4.7 / 9.4 O | 3.6 / 5.8 U | 4.7 / 12.2 O | 5.0 / 7.0 V | 76.6 |
| MUI Core + X + Cockpit L4 | 2.5 / 10.0 I | 4.5 / 14.4 O | 3.2 / 10.2 I | 4.5 / 9.0 V | 4.3 / 8.6 O | 4.5 / 7.2 O | 4.7 / 12.2 O | 3.4 / 4.8 V | 76.4 |
| Ant 6 Core + Cockpit L4 | 2.8 / 11.2 I | 4.2 / 13.4 O | 3.2 / 10.2 I | 3.7 / 7.4 V | 4.0 / 8.0 O | 4.3 / 6.9 O | 4.7 / 12.2 O | 5.0 / 7.0 V | 76.4 |
| React Aria + 自建完整 L3/L4 | 2.0 / 8.0 V | 3.8 / 12.2 V | 3.2 / 10.2 I | 5.0 / 10.0 V | 4.8 / 9.6 V | 5.0 / 8.0 V | 4.3 / 11.2 O | 5.0 / 7.0 V | 76.2 |

分数没有把“已有代码”计为架构正确性。React Aria 的 10/10 迁移分只表示迁移事实；它的 L4 低分来自本仓库的
实际结果。PatternFly 与 Fiori 的 CJK/品牌分仍标 U，必须由中文真实 fixture 的 PoC 决定。

## 9. P1 / P2 / P3 比较

| 路线 | Web/Windows dense | iOS 原生任务 | 现有复用 | Omnigent | 长期复杂度 | 判断 |
|---|---:|---:|---:|---:|---:|---|
| P1 Web-first：React DOM + Tauri/Capacitor | 5 | 2.5 | 5 | 4 | 4 | 最可逆起点；不能把 desktop UI 原样装入 iOS |
| P2a RN/Expo + RN Windows | 2.5 | 4.5 | 1.5 | 2.5 | 2.5 | 不适合 dense Windows 全量面；版本与生态风险高 |
| P2b Flutter | 3 | 4.3 | 1 | 2.8 | 2.5 | 平台覆盖成立，Cockpit 资产与生态重建代价过高 |
| P3 分层混合 | 5 | 4.5 | 4 | 4 | 2.8 | **最佳终态**；必须用 route manifest 防止产品分叉 |

推荐：以 P3 为目标共享模型，以 P1 为第一批容器验证。Windows 首选 Tauri，Electron 只作为 WebView/调试/嵌套
内容确有 blocker 时的 fallback。iOS 不承诺功能全等；必须让表/树/图使用语义等价的 focused workflow。

## 10. 共享与平台专属边界

```text
packages/
├── contracts            API schemas / Authority / error taxonomy
├── domain               pure selectors / commands / state machines
├── route-manifest       stable surface IDs / deep-link codecs / history intent
├── design-tokens        semantic JSON tokens, not CSS-only variables
├── floorplan-spec       slot schema / responsive intent / a11y names
├── test-scenarios       Gherkin-like task journeys and fixtures
├── web-ui               PatternFly or UI5 implementation + Cockpit patterns
├── ios-ui               focused native patterns if trigger reached
└── platform-bridges
    ├── browser
    ├── tauri-windows
    └── capacitor-ios / expo-ios
```

共享：概念、route ID、Contract、Authority、state machine、语义 token、错误分类、可访问名称、fixture、任务场景。

不共享：DOM/JSX、Tree/Grid/Graph Renderer、Window/Safe Area、keyboard/touch 布局、file/notification/deep-link bridge。

## 11. 全页面到 Floorplan 的摘要映射

完整 slot、桌面/手机/Windows 变体见
[`cockpit-floorplan-system-v1.md`](../design/30-interfaces/cockpit-floorplan-system-v1.md)。

| 页面族 | Cockpit Floorplan | PatternFly 实现 | Fiori/UI5 实现 |
|---|---|---|---|
| 今日 | F1 Attention Worklist | Page + Toolbar + DataList/Primary-detail | Worklist + Dynamic Page |
| 助理对话 | F8 Conversation | Page + ChatBot extension/custom stream | Dynamic Page + custom conversation |
| Automation | F3 List–Object | Primary-detail + Drawer/Form | List Report + Object Page/FCL |
| 运行中心 | F5 Dense Operations | Table/DataView + detail drawer | List Report + Object Page |
| 执行台 | F9 Embedded Workbench | filled PageSection + state boundary | full-screen Dynamic Page custom content |
| Space resource tree | F0 Context Shell | multiple PageSidebarBody + Tree | Shell + SideNavigation/Tree custom composition |
| Goal/Project/Role/Infra | F2 Object Workspace | Page/Breadcrumb/Tabs + Cockpit slots | Object Page |
| Intent/System architecture | F4 Hierarchy Browser | Tree + Primary-detail + splitter | Tree + Flexible Column Layout |
| Task | F6 Board/DAG + Object Detail | ToggleGroup + Drawer/Primary-detail | Dynamic Page custom view + Object Page |
| Team | F7 Graph + Object Detail | Topology + accessible index + drawer | custom graph + FCL/object page |
| Infra | F5 Dense Operations | compact Table + filters + exception band | Analytical/List Report + Object Page |
| Knowledge/Files | F3 Index–Reader | Primary-detail + splitter | Flexible Column Layout |
| Health/Settings | F5/F10 | Table/List + Form/DescriptionList | Worklist/List Report + Object Page |

## 12. Top 2 隔离 PoC 计划

位置建议：

```text
experiments/cockpit-enterprise-ui-poc/
├── fixtures/algorithm-practice.ts
├── shared/route-harness.ts
├── patternfly/
├── ui5-fiori/
├── container/tauri/
├── container/capacitor/
└── evidence/
```

两个实现必须共享 fixture、route harness、scenario IDs 和测量脚本，不共享 UI 组件。

| 场景 | 必测 | 退出门槛 |
|---|---|---|
| A Space/Project 深链 | Context tree、四 Tab、Task、Session、Back/refresh | 10 层 context 可辨；URL 无损；手机不出现压缩树 |
| B Tree-detail | 1000+ 节点、搜索祖先、键盘、virtualization | 无 page scroll 爆炸；完整键盘旅程；mobile drill-in |
| C Runtime | 固定/隐藏列、错误、partial、detail 选择 | 1440/1024/Windows scale 100/150/200% 可用 |
| D Team graph | Cytoscape、index、detail | 无鼠标可完成节点定位；detail 不遮关键图上下文 |
| E Reader/files | 三栏、代码块、滚动恢复 | 深链/Back 恢复文档和 scroll；390px 单栏 |
| F Container | 登录、link、file、clipboard、network、Omnigent | iOS 真机 + Windows 签名构建；无虚假“iframe 已出现即通过” |

量化记录：开发依赖、runtime gzip、首屏/交互延迟、组件与自建 LOC、CSS override 数、axe/键盘结果、
真机内存、冷启动、授权成本、升级警告。

## 13. 推翻当前推荐的证据

以下任一证据会要求改写结论：

1. PatternFly 方案需要为 F0—F10 中 6 个以上 floorplan 自建超过 60% 布局/行为；
2. PatternFly 中文紧凑模式或 iOS WebView 键盘/触控出现 blocker；
3. UI5 freestyle 以少于 PatternFly 的 Cockpit-owned LOC 完成全部场景，且 token override 不依赖脆弱内部 selector；
4. UI5 的品牌/密度/CJK 调整造成升级不可持续；
5. Tauri 的系统 WebView 对 Omnigent 登录、嵌套 Web 内容或键盘焦点存在无法规避的 blocker；
6. Capacitor focused workflow 的任务成功率低于 95% 或 native bridge 缺 3 项以上必需能力；
7. RN/Flutter 同场景 PoC 证明单 Renderer 的自建量、a11y 和性能显著优于 P3；
8. iOS 产品范围被确认只需要通知/审批/对话等 5 个以内流程，或反过来要求全功能离线，两者都会改变 Renderer 权重。

## 14. 第二阶段场景 A Web PoC 回填

隔离原型已落在 [`experiments/cockpit-enterprise-ui-poc`](../../experiments/cockpit-enterprise-ui-poc/README.md)，
实测详情见 [`scenario-a-web-validation.md`](../../experiments/cockpit-enterprise-ui-poc/evidence/scenario-a-web-validation.md)。

| 证据 | PatternFly | UI5/Fiori | 对判断的影响 |
|---|---|---|---|
| React 19 + TS6 + Vite8 production build | 通过 | 通过 | 两者技术硬门槛继续通过 |
| 1440 Project/Object/Task | 通过 | 通过 | 两者均能表达 F0/F2/F6 |
| 390px focused workflow | full-width Drawer | FCL 自动 `0/100/0` | UI5 原生 L4 响应式证据更强；PF 需要 adapter |
| direct URL + refresh | 通过 | 通过 | route ownership 可留在 Cockpit |
| 框架专属 authored TSX | 287 行 | 237 行 | UI5 在此单场景更紧凑，但样本不足以外推 |
| override CSS | 29 行 | 38 行 | 两者都有 Cockpit 适配成本 |
| app-specific gzip JS | 54.47 kB | 166.08 kB | UI5 必须进入拆包/深导入专项 |
| framework CSS gzip | 66.38 kB | 14.60 kB | PatternFly 必须验证 CSS/font 按需策略 |

场景 A 没有触发推荐反转：**PatternFly 仍保持第一候选，UI5/Fiori 保持接近的第二候选**。但结论更精确：

- PatternFly 的优势是 React DOM 集成、控制台组件与较小的 app-specific JS；弱点是没有自动给出 Cockpit
  mobile floorplan，Drawer/sticky/stacking 必须由平台 adapter 约束；
- UI5 的优势是 Object Page + FCL 直接编码 L4 主从关系，并在手机自动切为中栏单页；弱点是 bundle、slot
  seam、fit-content 与品牌 token 的工程约束更重；
- 本场景只覆盖 F0/F2/F6，不能用 8 张截图替代 Tree、dense runtime、Graph、Reader 和 container 证据。

## 15. 当前完成度与尚未完成项

已完成：代码 Screen Graph、分层审计、平台假设、Stage 0、硬门槛、证据表、初评分、Top 2、Floorplan 映射、
跨端共享模型、Founder RFC 草案，以及 Top 2 场景 A Web 原型、桌面/手机截图、语义快照、URL/刷新和生产构建。

未完成且不能用文档伪造：场景 B—F、iOS/Windows 构建、真实 Omnigent 容器、完整 a11y、dense 性能、
冷启动/内存、框架升级与最终 ADR。生产迁移继续冻结。
