# Cockpit UI Architecture Spike 验证报告

验证日期：2026-08-31
生产基线：`master@9c0b3440`
结论：**通过，可进入生产迁移。**

## 1. 验证范围

本 Spike 只验证 Cockpit 前端架构中层，不连接生产 API，也不写入业务数据：

- Standard Operations：页面身份、全宽二级 Tab、Toolbar、异常摘要、表格和 Dialog；
- Tree Browser：搜索保留祖先、展开/选择/焦点分离、行操作、详情和移动端 drill-down；
- Embedded Workbench：宿主全高布局、Provider 边界、载入状态、iframe 和独立打开 fallback；
- Light / Dark；
- 1440×960、1024×820、390×844；
- React Aria 交互、Storybook、键盘、axe 与 Web Interface Guidelines。

## 2. 环境与依赖

- Node.js `20.20.2`，npm `10.8.2`；
- React / React DOM `19.2.8`；
- React Aria Components `1.20.0`；
- Vite `8.2.2`，Tailwind CSS `4.3.3`，TypeScript `6.0.2`；
- Storybook / addon-a11y `10.5.10`；
- Lucide React `1.38.0`。

依赖只安装在 `experiments/cockpit-ui-architecture-spike/`，生产 `cockpit/web` 在验证期间无改动。

## 3. 构建结果

| 检查 | 结果 | 证据 |
|---|---|---|
| `npm run build` | 通过 | 3,123 modules；JS 417.18 kB / 128.02 kB gzip |
| `npm run build:storybook` | 通过 | 3,154 modules；静态 Storybook 成功输出 |
| npm audit | 通过 | 安装时 0 vulnerabilities |

Storybook 的大 chunk 提示来自隔离评审管理器与 axe，不进入 Cockpit production bundle；生产 bundle 大小必须在生产迁移阶段独立测量。

## 4. 浏览器与交互结果

| 能力 | Desktop | Tablet | Mobile | 结果 |
|---|---:|---:|---:|---|
| Standard 页面层级 | ✓ | ✓ | ✓ | 页面身份、子 Tab、Toolbar 和内容顺序稳定 |
| Tree Browser | ✓ 双栏 | ✓ 双栏 | ✓ 列表→详情→返回 | 无页面级横向溢出 |
| Embedded Workbench | ✓ | ✓ | ✓ | iframe、状态、fallback 与宿主边界清晰 |
| Light / Dark | ✓ | ✓ | ✓ | 语义色与焦点保持可读 |
| Dialog 焦点 | ✓ | ✓ | ✓ | Escape 关闭后焦点返回触发按钮 |
| Tabs 键盘 | ✓ | ✓ | ✓ | ArrowRight 切换选择并同步 URL |
| Tree 键盘 | ✓ | ✓ | ✓ | Arrow 导航；选择、展开和行操作状态分离 |
| 搜索保留祖先 | ✓ | ✓ | ✓ | `rfc` 命中时保留完整 ancestor path |

1024×820 通过运行时宽度检查：`documentWidth === viewport === 1024`。

## 5. 自动无障碍与规范审查

使用 Storybook 所带 `axe-core` 对 3 个代表页面分别在 Light 与 Dark 下执行完整规则扫描：

```text
Light: Standard 0 / Tree 0 / Workbench 0 violations
Dark:  Standard 0 / Tree 0 / Workbench 0 violations
```

第一次扫描真实发现并修复：

- Dark 主按钮白字对浅色 signal 背景对比不足；增加主题专用 `--on-signal`；
- Tree 次要元数据对比不足；提升其语义色层级；
- Light muted 与状态色处于 4.5:1 临界线以下；收紧 muted / success / warning / critical；
- Review bar 与全局状态不在 landmark 中；改为具名 `aside` 与 `nav`。

按 2026-08-31 拉取的 Vercel Web Interface Guidelines 人工检查：

- 有 skip link、单一 `h1`、语义 Button/Link/Table/Tree/Tab/Dialog；
- icon-only Button 均有 accessible name，装饰 icon 隐藏；
- focus-visible、focus-within、reduced motion、touch-action、safe area 已覆盖；
- 没有 `transition: all`、禁用缩放、阻止粘贴、无标签表单或 click-only `div`；
- `outline: 0` 仅用于复合 SearchField 内部 input，容器提供清晰 `:focus-within` 替代；
- 静态 fixture 的时间是验证文案，不代表生产日期格式实现；生产继续使用既有时间工具与 `Intl` 合同。

结论：无未说明的 blocker。

## 6. 视觉证据

证据位于 `output/playwright/cockpit-ui-spike/`：

- `standard-desktop.png`、`standard-tablet.png`、`standard-mobile.png`；
- `tree-desktop.png`、`tree-tablet-final.png`、`tree-mobile.png`、`tree-mobile-detail.png`；
- `workbench-desktop.png`、`workbench-tablet.png`、`workbench-mobile.png`、`workbench-mobile-dark.png`。

## 7. 限制与生产阶段义务

以下没有被静态 Spike 伪装成已验证：

- 真实 Omnigent 登录、跨域、WebSocket、Terminal、Session 生命周期与 ACL；
- 真实 Cockpit API、写入、权限与错误重试；
- 超过 50 个可见 Tree 节点的 virtualization；
- 最新 Team Capability Graph 的鼠标、键盘、触控与 fallback；
- Cockpit production bundle、全部页面与旧 CSS 删除成本；
- 生产 96 个基础视觉基线。

这些项目已进入全量实施计划的强制验收清单，不是后续可选项。

## 8. 架构建议

Spike 证明 React Aria + Cockpit Design System 能在不改变信息结构的前提下，统一 Standard、Tree Browser 与 Embedded Workbench 三类工作面。建议接受 RFC，并按可回滚批次进入生产迁移；React Aria 只能由 Design System 内部封装，业务页面不得直接形成第二套组件方言。
