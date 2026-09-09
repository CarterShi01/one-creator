---
name: cockpit-next-v2.6-core-workflow-review
description: Cockpit Next v2.6 two-stage Task, Context, Session and Notebook regression review
status: active
date: 2026-09-09
---

# Cockpit Next v2.6 核心工作流验收

本路径用于验收 v2.5.0 之后的两阶段 Task 规划、执行与发布 Context 分离、Task Session 回跳，以及
Notebook source 默认路由。自动化 fixture 用于稳定复现产品语义；真实数据路径用于最终体验判断。两者都通过才算
完成验收。

## 1. 先跑可重复的真实浏览器 case

从仓库根目录安装锁定依赖：

```bash
npm --prefix cockpit/web-next ci
```

打开 Playwright UI：

```bash
cd cockpit/web-next
npx playwright test --ui
```

在 UI 中依次运行 `ui-contract/smoke.spec.ts` 里的以下 case，并观看每一步：

1. `Space Tasks shows one Root per affair and preserves the project-local affair board`
2. `Knowledge Notebook canonicalizes an incomplete route to the explicit source view`
3. `M9 completes Project Task to Provider and Back without losing context`

也可以一次性运行相同路径：

```bash
npx playwright test --config playwright.ui-contract.config.ts ui-contract/smoke.spec.ts --project=chromium --workers=1 --headed --grep "Space Tasks shows one Root|Knowledge Notebook canonicalizes|M9 completes Project Task"
```

预期为 3 个 case 全绿。这里启动的是真实 Chromium 和真实 React 应用，只把 `/api` 响应固定为可审计 fixture；
不会创建付费 Provider 运行，也不会改动线上数据。

## 2. 真实 Cockpit Next 体验路径

正式 revision 发布后，用桌面浏览器登录 <https://oc-next.enjoyapier.cloud/>。若该 tag 尚未发布，先执行第 1 节，
不要把当前公网旧 revision 当成本次候选结论。

### A. Root Task 与执行 DAG

1. 直接进入 `/?v=map&kind=tasks`，或从左侧“空间”进入“任务看板”。
2. 选择一个显示“进入执行 DAG · N 个 Task”的事项 Root。
3. Root 详情应只表达事项目标、状态、负责人和 DAG 摘要，不应直接混入 `ATTEMPT / SESSION` 运行记录。
4. 点击“进入执行 DAG”。页面应显示 N 个执行节点；依赖方向可追溯，Root 是最终汇点，上游执行 Task 不会被误作
   多个并列事项。
5. 在 Root 详情展开“事项说明”。应能读取 `spec.md`；`brief.md` 和 `inherited.md` 各自保留契约与上游来源语义，
   `notes.md`、`findings.md`、`acceptance.md` 不应被合并成同一个不透明正文。
6. 点击“任务看板”返回，再点击“查看项目任务看板”。应回到同一项目的“任务”材料页，并保留刚才选择的 Task。

### B. Task → Session → 原 Task

1. 从同一 Root 再进入执行 DAG，选择已有 Session 的执行节点并点击“打开 Session 现场”。
2. Omnigent 工作区应在明确的 Provider 边界中打开；Cockpit 不伪造 Terminal、Files、Transcript 或 Diff。
3. 点击“返回 Task #…”后，应回到原项目、原 Task，而不是回到首页或另一个项目。
4. 返回后的事项 Root 仍不直接展示运行记录；重新进入执行 DAG 后，Attempt、Session、token 统计及人工接管入口才应
   出现在执行层。

### C. Notebook 默认视图

1. 打开 `/?v=memory&knowledge=notebook`，刻意不带 `notebook` 参数。
2. URL 应自动规范为 `notebook=source`，标题为“人的笔记”，“笔记速览”具有当前页状态。
3. 刷新页面，仍应停在 source 视图，不得跳到 Notebook Hermes 管理页或空白页。
4. 点击“笔记管理”，应进入 `notebook=agent`；再点“笔记速览”，应返回 `notebook=source`。

### D. Runtime 回跳与移动端边界

1. 打开 `/?v=workbench`，从“可继续的现场”进入一个 Session，再使用“返回全部现场”。焦点应回到原入口；
   “查看 Task #…”应进入关联 Task，而不是把 Session 来源与 Task 关系混为一谈。
2. 将视口切到 390 × 844，重复 A、C 两条路径。整页不应左右晃动；宽表可以在自己的容器内横向滚动。
3. 将浏览器缩放到 200%，主要导航、详情和返回入口仍应可达，文字不得覆盖关键动作。

## 3. 判定标准

以下任一项出现即不通过：一个事项被展示成多个并列 Root；Root 与执行节点的运行事实混在同一层；依赖方向或最终汇点
错误；进入 Session 后丢失项目/Task 来源；Context 文档边界消失；Notebook 无参数时进入空白或错误 tab；刷新改变
Notebook 语义；390px 下整页横向滚动；写动作绕过确认，或一次确认产生多次 Authority 写入。

记录不通过项时，请附上当前 URL、候选 revision、视口尺寸、Task/Session 标识和截图；不要只记录页面标题。
