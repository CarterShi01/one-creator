---
doc: todo
title: "Contexture 2.0 OC 适配：任务收尾 TODO"
status: open
owner: agent-interface
created: "2026-11-09"
related:
  - ./contexture-2-oc-adoption-plan.md
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}, "MD013": false} -->

# Contexture 2.0 OC 适配：任务收尾 TODO

本任务（Contexture 2.x 托管运行时 + OC 适配，managed 为唯一 Team 权威）于 2026-11-09 收尾。
已完成内容与证据见 [执行计划 §5](./contexture-2-oc-adoption-plan.md#5-进展记录)。以下是**未完成或未验证**的事项，
按建议顺序排列。GitHub CI 已停用期间，所有结论都来自本地门禁（2 核 arm64）。

## 1. 前端 UI 合约（Playwright）完整回归 —— 未完成验证

- 本次已把 `cockpit/web-next/ui-contract` 的 Team mock 换成 managed `oc.team-tree/2`
  （`fixtures.ts` 的 `managedM8TeamTree()`），并把 Team 相关断言改为 managed 语义
  （节点引用为 `ctxg:`、Team 目录只披露 metadata、`team_node=role:<graph>:<node>`）。
- 已验证：layout/smoke/managed-team 中与 Team 相关的用例除下一条外全部通过。
- **未通过/未定论**：`smoke.spec.ts`「M8 Team directory keeps a 500-Role fixture operable…」要求 10 s
  内渲染完成。实测约 16.2 s，但当时另一会话在跑整套 Playwright，系统负载约 17.8，结果不可信。
  - 待办：在空闲机器（或恢复的 CI）上重跑；若仍超时，排查 managed 树解析/渲染耗时。
- **未运行**：改动后的完整 CI 集合（`npm run test:ui-contract` 与 `core.spec.ts`、`a11y.spec.ts`）。
  - 待办：完整跑一遍并修复残留失败。
- 收尾时合入的 master（2cede1d7）上，`check_single_facade_host` 在系统负载约 14 时启动/请求超时。同一检查在低负载下
  曾连续两次通过（约 23 s）。待办：在空闲机器上复跑，确认 managed 启动（首次 seed 480 节点）与首个 Team 请求的耗时
  预算是否需要调整。
- 本机运行 Playwright 的前提（无 root）：
  - 浏览器：`npx playwright install --only-shell chromium`；
  - 系统库：用 `apt-get download` 取回并解包后，通过 `LD_LIBRARY_PATH` 指向；
  - 字体：同法取 `fonts-dejavu-core`、`fonts-wqy-microhei`，用 `FONTCONFIG_FILE` 指向。缺字体时页面文字宽度为 0，
    Playwright 会判定为 hidden。

### 接力机器需复跑（本机负载 12–20 下超时，非崩溃）

在 `feat`/master 最新提交上，于空闲机器依次执行：

- `python -m oc_app.tests.check_single_facade_host`
- `python -m oc_app.tests.check_runtime_http`（60 s 启动预算）
  - 本机已在放宽预算下通过两者（`OC_TEST_STARTUP_TIMEOUT=400 OC_TEST_REQUEST_TIMEOUT=120`；负载约 9–16 时首启 seed
    约 90 s、单次 discover 约 11 s），功能已确认正确。待办仅是在空闲机器上用默认预算（60 s / 5 s）确认时间达标。
- ~~`python -m unittest oc_app.tests.test_graph_managed`~~ 已在本机 managed-only 版本上完整通过（18/18，约 28 min）。
  复跑需 `OC_NODE` 指向 Node 22，且 `cockpit/panel` 已 `npm ci && npx tsc -p .`。
- `cockpit/web-next` 下 `npm run test:ui-contract`（含 500-Role 用例的 10 s 预算）

## 2. Personal 恢复引擎 —— 未开始（需 Docker 环境与发布方设计）

- `deployment/personal_restore.py` 仍按旧的五服务 OpenViking 版 Personal 编排恢复。当前 Personal 为九服务
  （edge、panel、oc-app、kanboard、prefect-server/postgres、omnigent-server/postgres、work-automation），
  已无 OpenViking。
- 待办：
  - 按新服务集定义每个服务的数据备份任务、恢复顺序与业务探针；
  - 把 managed 图存储（Storage Catalog `oc.runtime-graph`，owned backup `tree` 资源）纳入恢复；
  - 在可运行 Docker 的环境做真实恢复演练。

## 3. 部署切换与运维

- 新实例首次启动会自动 seed 空存储（已实现）。已有 Personal 实例升级到本版本时，需确认：
  - 图存储所在卷可写；
  - 自动化 worker 已配置 `OC_AUTOMATION_TEAM_URL` / `OC_AUTOMATION_TEAM_TOKEN`（缺失即拒绝启动）；
  - 外部脚本/客户端改用 discover 返回的 `ctxg:` 引用（managed MCP 不接受路径字符串）。
- 已完成：`deployment/doctor.py` 增加 `managed-graph-store` 检查（`data/oc/state/graph/runtime` 不存在 = 首启 seed；存在则
  必须是可写的真实目录，不能是链接）；链/回执/语义的离线校验用 `graph_admin doctor`。

## 4. 代码层遗留

- 已完成：`build_service_host` 改为 managed-only（缺 `graph_config` / `team_catalog` / `managed_graph_factory` 即拒绝），
  调用方统一用 `graph_managed.managed_service_options()`；static/shadow Host 组合与对应测试已删除。
- 前端 `operations.api` 的 Team 视图对 managed 只显示 metadata。若要在 Team 页展示 Skill 流程正文或 Tool 契约，
  需走受治理的指令披露（typed-template 审阅），不能回退静态说明。

## 5. 框架（contexture-mcp）后续

- TypeScript / Go 移植尚未包含 R01–R14 与 2.1.x 的改动（Python 为参考实现）。端口义务见框架
  `spec/managed/decisions.md`。
- Journal 磁盘压缩/归档未做（每条记录一个文件，持续增长）。
- 规范开放问题 Q01–Q06 未决。
- 10k/100k 级耐久矩阵、物理断电持久性仅外推或未验证。
