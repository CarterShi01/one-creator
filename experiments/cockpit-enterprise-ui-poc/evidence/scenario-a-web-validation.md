---
doc: poc-evidence
title: "Cockpit 企业 UI Top 2 PoC：场景 A Web 验证"
status: scenario-a-web-complete
as_of: "2026-09-01"
environment: "Linux · Firefox via Playwright CLI · production preview"
---

# 场景 A Web 验证

## 1. 结论

两个候选都能在不改变 Cockpit 业务语义和 URL 的前提下完成：

```text
Space → Project algorithm_practice
      → Overview / Intent / Memory / Work
      → Task #305 → Task detail
```

当前推荐顺序不反转：PatternFly 仍是 Web L3 第一候选，UI5/Fiori 是非常接近的备选。PoC 同时证明：

- PatternFly 更接近现有 React DOM 代码和控制台视觉，但 mobile Drawer 需要明确的 viewport、transform 与
  stacking adapter；
- UI5 的 Object Page/FCL 对对象页和响应式主从关系约束更强，390px 下会把
  `TwoColumnsMidExpanded` 自动解析为 `[0px, 100%, 0px]`；但 custom slot、fit-content 高度和视觉 token
  必须由适配层统一处理；
- 两者都不能替代 Cockpit-owned 的 route manifest、Context Trace、Authority/evidence 和平台变体。

## 2. 实验隔离

| 项目 | 共享 | 不共享 |
|---|---|---|
| 业务 | fixture、Project/Task/Attempt 语义 | 无 |
| 导航 | URL codec、History push/replace、deep link | Tab/Drawer/FCL 实现 |
| 设计 | 语义 token、F0/F2/F6 slot 规则 | React UI 组件和框架 override |
| 构建 | React 19.2.7、TS 6.0.2、Vite 8.1.1 | 独立 HTML entry 与框架 bundle |

PatternFly 入口使用真实 `Page`、`TreeView`、`Tabs`、`Drawer`、`Label`、`Button`；UI5 入口使用真实
`Tree`、`ObjectPage`、`ObjectPageTitle/Header/Section`、`FlexibleColumnLayout` 和 `Button`。

## 3. 生产构建证据

`npm run build` 于 2026-09-01 连续通过；0 个 TypeScript error。Vite 共转换 2369 个 module，并对 UI5
入口给出单 chunk 超过 500 kB 的警告。

| 产物 | minified | gzip | 说明 |
|---|---:|---:|---|
| shared React/route JS | 194.91 kB | 62.46 kB | 两入口共同加载 |
| PatternFly entry JS | 183.57 kB | 54.47 kB | 不含 shared |
| PatternFly CSS | 757.41 kB | 66.38 kB | 含 PatternFly base；字体另计 |
| UI5 entry JS | 794.21 kB | 166.08 kB | 未做 deep-import / lazy 优化 |
| UI5 CSS | 96.79 kB | 14.60 kB | 含 UI5 static theme CSS |
| Cockpit shared CSS | 11.00 kB | 3.04 kB | 两入口共同加载 |

这不是最终性能结论。单次 localhost Firefox 导航中，PatternFly/UI5 的 `DOMContentLoaded` 分别约
561 ms / 1081 ms；两次请求缓存状态不同，数值只能作为“UI5 需要专项拆包”的方向性证据，不能用于产品 SLA。

实验自有代码量：PatternFly 287 行 TSX + 29 行 override CSS；UI5 237 行 TSX + 38 行 override CSS；
共享 fixture/route/base CSS 415 行。样本仅覆盖一个场景，不能外推全部 F0—F10。

## 4. 浏览器矩阵

| 候选 | 1440 × 960 | 390 × 844 | 深链刷新 | Console error | 关键结果 |
|---|---|---|---|---:|---|
| PatternFly 6.6.1 | 通过 | 通过 | 通过 | 0 | desktop inline Drawer；mobile full-width detail；URL 保留 `ptab=work&task=305` |
| UI5 WCR 2.26.0 | 通过 | 通过 | 通过 | 0 | desktop FCL `33/67/0`；mobile FCL `0/100/0`；URL 保留 `ptab=work&task=305` |

语义快照确认两入口均暴露 navigation、tree/treeitem、tablist/tab、main/region、button 等结构。已确认
focus-visible 样式和鼠标/触控尺寸；完整 roving-tab keyboard journey、axe、VoiceOver/Narrator、高对比和 200%
缩放尚未执行，不能记为 a11y 通过。

## 5. 修复与反转证据

### PatternFly

1. `Page` 在未显式传 `sidebar={null}` 时会保留默认 sidebar grid column；PoC 改为显式关闭，由 Cockpit
   F0 Shell 自己拥有 Context Navigator。
2. PatternFly Tabs 自身的 `position: relative` 覆盖 mobile sticky 语义，需由 adapter 明确 sticky contract。
3. inline Drawer 在 mobile 仍带框架 transform，且 Drawer content 的 z-index 高于 panel；需在 mobile variant
   中显式解除 transform、提升 panel stacking、改成全宽 detail。

### UI5/Fiori

1. FCL slot 接收自定义 React 组件时不会自动把 `slot` 透传到其根；必须使用原生 wrapper 或显式透传。
2. Object Page `fitContent` 提供正确的剩余高度，但 FCL 不能再使用 viewport 猜测高度；应使用父级 `height: 100%`。
3. FCL 响应式列模型是本轮最强的原生 floorplan 证据：同一路由、同一 `TwoColumnsMidExpanded` 在 desktop
   为 `[33%, 67%, 0]`，mobile 为 `[0px, 100%, 0px]`。
4. 组合式 Vite dev server 在先加载 PatternFly 后预打包 UI5 时出现过一次 optimizer/MIME 错误；production
   build/preview 无错误。需用最小复现判断是 Vite 8 缓存竞态还是 UI5 dev 兼容性，暂不计硬门槛。

## 6. 截图与语义快照

截图位于仓库根的 `output/playwright/cockpit-enterprise-ui-poc/`：

- `patternfly-desktop-overview.png`
- `patternfly-desktop-task-detail.png`
- `patternfly-mobile-work.png`
- `patternfly-mobile-task-detail.png`
- `ui5-desktop-overview.png`
- `ui5-desktop-task-detail.png`
- `ui5-mobile-work.png`
- `ui5-mobile-task-detail.png`
- 对应的 `*-snapshot.md` 语义树。

## 7. 当前不能提供的证据

当前环境是 Linux 且无 sudo/Chrome：浏览器实测使用隔离安装的 Firefox。以下未执行：

- iOS 真机 / Safari / VoiceOver / Universal Link / safe area / Capacitor；
- Windows 11 / WebView2 / Tauri 签名构建 / 100%、150%、200% scale / Narrator；
- Omnigent 登录、cookie、iframe、Terminal、Files、download、clipboard；
- 1000+ Tree、dense runtime table、Team graph、Reader/files、冷启动、内存；
- axe、high contrast、reduced motion 和完整 keyboard journey。

它们仍是最终 ADR 的硬门槛，不得以本场景截图替代。

## 8. 下一批实验

1. 场景 B：1000+ 节点 Tree-detail，验证搜索祖先、虚拟化和完整键盘旅程；
2. 场景 C：Runtime dense table，验证列固定、partial/error、Windows scale；
3. 场景 D/E：Team graph + accessible index、Reader/files 滚动恢复；
4. 场景 F：Tauri Windows 和 Capacitor iOS 真机容器；
5. 对两入口做 deep-import/code-split、axe 与框架 patch/minor upgrade 回归。
