---
doc: rfc
title: "Cockpit UI 与跨平台架构 RFC（Founder Review 草案）"
status: proposed-for-poc-only
owner: cockpit
created: "2026-09-01"
related:
  - cockpit-enterprise-ui-framework-cross-platform-research-brief
  - cockpit-next-full-frontend-migration-execution-plan.md
  - ../research/cockpit-enterprise-ui-cross-platform-research-2026-09-01.md
  - ../design/30-interfaces/cockpit-floorplan-system-v1.md
---

# Cockpit UI 与跨平台架构 RFC（Founder Review 草案）

> 当前草案只请求批准 Top 2 隔离 PoC，不请求批准生产迁移，也不宣称最终框架已经胜出。

## Decision

- Rendering/platform route:
  - 目标终态采用 P3 分层混合；
  - Web 与 Windows 密集 Cockpit 使用 React DOM；Windows 第一候选容器为 Tauri 2；
  - iOS v1 先验证 focused Web workflows + Capacitor 8，保留达到量化触发器后转 Expo/React Native；
  - Graph、Omnigent/Terminal 等指定为 Web surface，不承诺原生重写。
- Implementation component system:
  - Top 2A：PatternFly React 6.6.1；
  - Top 2B：UI5 Web Components for React 2.26.0；
  - 不在一个 runtime 中混用两套体系。
- Floorplan methodology:
  - 两方案统一实现 Cockpit F0—F10 Floorplan Contract；
  - 设计方法参考 Fiori Object Page、Worklist/List Report、Flexible Column Layout，
    但现有 Contract 不改为 OData/Fiori Elements。
- Cockpit-owned patterns:
  - Surface Manifest / route adapter；
  - Context Trace；
  - Object Workspace / Evidence Footer；
  - Graph + Accessible Index；
  - Embedded Workbench boundary；
  - platform-specific focused workflow variants。
- Application state ownership:
  - URL 拥有需要 deep link/刷新/Back 恢复的状态；TanStack Query 5 拥有 Server State；
  - React local state/reducer 拥有组件局部交互和表单；
  - Zustand 5 拥有有界的跨组件 UI 会话/偏好，按 app-session、preferences、workspace-ui 拆分；
  - 后端/`frontend-core` state machine 拥有业务生命周期；Platform Bridge 拥有平台能力；
  - 禁止建立镜像 URL、Query、ACL 或业务事实的全局 god store。
- Code architecture:
  - `web-next` 按 app/routing/query/state/platform/design/ui/floorplans/surfaces 分层；
  - Surface 采用垂直模块、唯一公开 `index.ts` 和单向依赖；CI 禁止 deep import、循环依赖和无 owner 的公共垃圾目录；
  - 详细实施标准见 `cockpit-next-frontend-implementation-standard.md`。
- Migration/coexistence boundary:
  - PoC 位于 `experiments/`，不修改 `cockpit/web`；
  - 最终 Review 前不安装生产依赖、不迁移页面、不删除 React Aria；
  - 若未来采纳，按 surface vertical slice 共存，不能让业务页面同时消费两套组件系统。

## Why

### Cockpit evidence

- 真实路径达到 Global → Space → Project → object material → Task → Attempt → Session → Omnigent；
- URL 已保存对象、材料、Task、Intent、Reader、Role、File 和 Runtime 选择；
- 当前 `PageScaffold/PageTabs` 统一了外观顺序，但没有 route→floorplan、主从/三栏、对象 slot 和平台变体编译；
- Tree、Graph、Table、Reader、Conversation 与 Workbench 需要不同工作面，不能用一个 Dashboard template 收口。

### Official evidence

- PatternFly 有可编码的 Page、多 Sidebar body、Nav、Tree、Table、Drawer 和 Primary-detail；
- Fiori 对 Worklist、List Report、Object Page 与 Flexible Column Layout 有最完整的适用规则；
- UI5 Web Components React 支持 React 18/19 且 Apache-2.0；PatternFly 支持 React 17—19 且 MIT；
- Ant 6 与当前 ProComponents 的 peer range 未对齐；EUI 当前不支持 React 19/TS6 且许可证风险更高；
- Tauri、Capacitor、Expo/RN、Flutter 都能到达目标平台，但 DOM 组件不能直接复用到 Native/Flutter Renderer。

### PoC evidence

- 场景 A Web 子集已完成：两候选都通过 `Space → Project → 四 Tab → Task #305 → detail` 的
  1440px/390px、direct URL、Back/refresh 与 production build；
- PatternFly 需要 mobile Drawer/sticky/stacking adapter；UI5 FCL 在 mobile 自动形成中栏单页，但需要
  custom slot 与 fit-content adapter；
- PatternFly/UI5 app-specific gzip JS 分别约 54.47/166.08 kB；PatternFly/UI5 framework CSS 分别约
  66.38/14.60 kB。它们是未优化 PoC 数值，只用于决定下一轮拆包任务；
- 详细证据：[`scenario-a-web-validation.md`](../../experiments/cockpit-enterprise-ui-poc/evidence/scenario-a-web-validation.md)；
- 场景 B—F、真机/Windows 构建、完整 a11y、性能、许可与升级回归仍是最终 Decision 的必需条件。

## Rejected alternatives

| Candidate | Concrete rejection reason | Revisit trigger |
|---|---|---|
| 保持当前 React Aria，不增 L4 compiler | 已有实现证明页面仍可自由拼装；不能只靠 primitives 解决对象页/主从/上下文导航 | 自建 compiler 以更少代码通过全部同场景 PoC |
| Ant 6 + ProComponents | 当前 ProComponents 2.8.10 peer 只覆盖 Ant 4/5 | 官方兼容 Ant 6 且深层 PoC 更优 |
| Carbon | 治理/a11y/表格强，但 Object Page/FCL/复杂层级 catalogue 不足 | 自建缺口低于 Top 2 |
| MUI Core + X | Tree/Grid 强，但 Shell/Floorplan 仍需自建，关键 Pro 能力有按开发者商业授权 | 总成本和自建量显著优于 Top 2 |
| Fluent UI v9 | Windows 视觉和组件治理强，但 Web/Native 是不同实现，Cockpit L4 仍需自建 | Windows 成为绝对主端且 Floorplan PoC 补齐 |
| React Spectrum 2 | a11y、touch、locale 强，但 Adobe 视觉与企业 Floorplan 缺口大 | 官方补齐相关 floorplan |
| EUI | React/TS peer 不符，Elastic/SSPL 双许可与品牌边界不满足硬门槛 | 兼容和法务条件改变 |
| Angular Material/CDK | 全量 L1 重建，没有足够 Cockpit 专属收益 | 出现被 PoC 证明的独有治理优势 |
| RN Windows / Flutter 单 Renderer | DOM/Cytoscape/iframe/a11y/E2E 资产重建，dense desktop 生态未知 | 单 Renderer PoC 的总成本和效果显著更优 |

## Frozen semantics

- IA：六个一级入口、Space 四域、Project/Team/System 的既有稳定 Tab/Lens 不变；
- URL/deep link：query-param、legacy migration、push/replace、Back/Forward 不变；
- Authority/contracts：不新增前端业务推断，不改变 Browser → Panel → OC App、ACL 或 truth source；
- Omnigent boundary：Session、Terminal、Files、Transcript、Diff 和内部导航继续由 Omnigent 拥有。

## Cross-platform sharing model

- Shared across all platforms：IA、surface ID、deep-link codec、Contract、Authority、domain/state machine、
  error taxonomy、semantic tokens、accessible names、fixtures、task scenarios；
- Web-specific：DOM L3、dense table/tree/graph、Cytoscape、iframe、browser history/scroll；
- iOS-specific：safe area、touch drill-in、Universal Link、push/share/clipboard、native file picker、WebView/external boundary；
- Windows-specific：WebView2/Tauri permission scope、protocol link、file shell、notification、update/signing、window/pop-out。

## Risks and mitigations

| Risk | Mitigation / proof |
|---|---|
| PatternFly 仍缺完整 Floorplan catalogue | 用同一 F0—F10 contract 做 PoC；统计每场景自建 layout/behavior LOC |
| Fiori/UI5 视觉过强、CSS 覆盖脆弱 | 只用 public token/theme seam；记录 override selector；升级一次 patch/minor 验证 |
| 双系统拼接 | 最终只能选择一个 runtime L3；Fiori 方法可成为规范但不混入 UI5 runtime |
| iOS 只是缩小桌面 | v1 明确 focused scope；tree/table/graph 必须语义等价重排；任务成功率门槛 95% |
| Tauri system WebView 差异 | Windows/iOS 真实构建；Omnigent login/cookie/focus/download 专项测试；Electron fallback |
| Native/Web route 分叉 | surface IDs 与 deep-link codecs 共享；平台 UI 只实现 manifest variant |
| 商业许可 | MUI X 等 Pro 项不进入 Top 2；最终 SBOM 与第三方 notice 审核 |
| a11y 虚假通过 | axe + keyboard + VoiceOver/Narrator + high contrast + 200% scale |
| 迁移风险 | production 继续冻结；未来逐 surface、双读截图/Contract、可回退，无 schema/data migration |

## Remaining PoC scope

本轮研究授权已用于创建隔离实验并完成场景 A Web 子集。后续仍只允许：

1. 在 `experiments/cockpit-enterprise-ui-poc/` 内完成场景 B—F；
2. 为 PatternFly 与 UI5/Fiori 继续使用同一真实 fixture、route harness 和 scenario；
3. 补齐 iOS/Windows、Omnigent、a11y、性能、升级与许可证据；
4. 回填本 RFC 的最终分数、推荐/备选/否决理由；
5. 再次 Founder Review 后才允许编写生产迁移计划。
