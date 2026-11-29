---
doc: design
title: "系统用户旅程与 E2E 合同"
status: current
summary: "E2E 从可见页面验证请求、权威终态与刷新后持久性；contract 证明隔离合同，full 只证明显式绑定的真实现场。"
canon_ref: verification
last_reconciled: "2026-11-12"
owns: [e2e]
---

# 系统用户旅程与 E2E 合同

术语索引：[Project](../glossary.md#project)、[Team](../glossary.md#team)。

术语索引：[authority](../glossary.md#authority)、[Hand](../glossary.md#hand)、
[Task Lease](../glossary.md#task-lease)、[Task DAG](../glossary.md#task-dag)、
[Application](../glossary.md#application)、[Domain](../glossary.md#domain)。

## 操作者入口

仓库 E2E 入口是 `e2e/run.sh`：

```bash
bash e2e/run.sh check
bash e2e/run.sh check --all
bash e2e/run.sh release
bash e2e/run.sh review --feature manual-work
bash e2e/run.sh status
bash e2e/run.sh cleanup <run-id>
```

`check` 按 Git 改动选择 capability，再展开依赖及完整 Journey；`--all` 选择整个可执行集合。
`release` 组合隔离预检及所选能力具备的 full 阶段，结束时清理本次拥有的资源。
`review` 只接受有 live-qualified Journey 的能力，并保留现场直至显式 cleanup。可先给这些动作加
`--plan` 查看选择，不启动业务环境。

`e2e/plan.mjs` 遇到没有 capability 映射的产品文件会失败，不默认为无影响。文档改动本身不要求真实模型；
但改了手册构建代码或页面入口，仍需运行对应构建和 UI 合同测试。

## 证据模式

| 模式 | 现场 | 结论 |
|---|---|---|
| contract | 隔离实例、测试身份、确定性外部 wire、生产前端构建 | OC 页面对接真实产品 HTTP/Application 的合同成立 |
| full | 显式指定实例、短期会话、Project 与必要外部依赖 | 仅该现场、所选 Journey 的业务闭环成立 |

线上 full 要求预签发会话与绑定 Project；review 还校验 Founder 身份。缺少条件即失败，不允许任意账户、
跨机 fallback 或静默跳过。涉及 Agent 语义的证据还需真实 Agent、可辨识语义结果、有效租约记录，以及该
测试要求的用量证据。contract 的 stub 不等于真实执行成功。

## 可执行集合与覆盖账目

`e2e/coverage-manifest.json` 声明 capability、Journey、Case、模式、spec 和路径；一个 Case 被选中时
仍执行它所在的完整 Journey。当前集合包括身份、Project 材料、人工 Task DAG、信息处理、Team、资源文件、
已允许的 Agent 与设备、诊断、移动端消息、外部 Agent 自动化记录边界和人的租约控制。

各能力的 full 资格不同，不能把整份清单称为全量线上验收。manifest 中不具备执行入口的义务只进入总账，
不计作可执行或通过。`e2e/validate-inventory.mjs` 验证这条边界；`e2e/inventory.test.mjs` 提供账目、
非法重分类和选择器红绿例。清单数量由文件计算，文档不抄固定数字。

## 一条合格旅程

1. 环境编排只准备最小前置数据，不预造待验业务结果。
2. Playwright 经页面可见的导航、输入、点击或键盘发起业务动作。
3. 请求经过生产前端与 OC 产品 `/v1`；不得用浏览器路由 mock 代替 OC 业务响应。
4. 同时断言可见反馈、关键请求与业务 authority 终态。
5. reload、重登或新 browser context 后重新找到同一事实，排除前端暂存造成的假成功。
6. receipt 记录执行身份、选中阶段、结果、资源归属及可复盘证据；清理只处理当前 run 拥有的资源。

UI contract、Domain selftest、HTTP contract 和接口探针都是必要内层验证，但不能替代这条路径。
具体可达页面与帮助入口见[界面合同](../30-interfaces/cockpit.md)。

代码锚点：`e2e/run.sh:1`、`e2e/plan.mjs:1`、`e2e/coverage-manifest.json:1`、
`e2e/validate-inventory.mjs:1`、`e2e/inventory.test.mjs:1`、`e2e/run-receipt.mjs:1`。
