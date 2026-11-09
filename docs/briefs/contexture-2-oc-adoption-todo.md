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
已完成内容与证据见 [执行计划 §5](./contexture-2-oc-adoption-plan.md#5-进展记录)。以下记录本次接力机器的
收尾状态及仍需后续推进的事项。GitHub CI 已停用期间，所有结论都来自本地门禁与真实 Docker 全栈验收。

## 1. 前端 UI 合约（Playwright）完整回归 —— 已完成

- 本次已把 `frontend/web/ui-contract` 的 Team mock 换成 managed `oc.team-tree/2`
  （`fixtures.ts` 的 `managedM8TeamTree()`），并把 Team 相关断言改为 managed 语义
  （节点引用为 `ctxg:`、Team 目录只披露 metadata、`team_node=role:<graph>:<node>`）。
- 已验证：web UI 合同 85/85、a11y 4/4、client UI 合同 49/49；500-Role 场景在空闲机器预算内通过。
- `check_single_facade_host` 默认预算通过；`check_runtime_http` 默认预算 41.8 s 通过；managed Team/HTTP 图测试
  28/28 通过。首个 Team 投影的 CPU 密集 canonical digest 已改为每代只计算一次并在线程执行，避免阻塞 ASGI 主循环。
- 本机运行 Playwright 的前提（无 root）：
  - 浏览器：`npx playwright install --only-shell chromium`；
  - 系统库：用 `apt-get download` 取回并解包后，通过 `LD_LIBRARY_PATH` 指向；
  - 字体：同法取 `fonts-dejavu-core`、`fonts-wqy-microhei`，用 `FONTCONFIG_FILE` 指向。缺字体时页面文字宽度为 0，
    Playwright 会判定为 hidden。

### 接力机器复跑结果

在 `feat`/master 最新提交上，于空闲机器依次执行：

- `python -m oc_app.tests.check_single_facade_host`
- `python -m oc_app.tests.check_runtime_http`（60 s 启动预算）
  - 两者已在默认预算（60 s / 5 s）通过。
- ~~`python -m unittest oc_app.tests.test_graph_managed`~~ 已在本机 managed-only 版本上完整通过（18/18，约 28 min）。
  复跑需 `OC_NODE` 指向 Node 22。
- `frontend/web` 下 `npm run test:ui-contract`（含 500-Role 用例的 10 s 预算）已通过。

## 2. Personal 恢复引擎 —— 已由完整实例快照替代

- 部署整合已移除旧五服务 OpenViking 恢复器；当前 Panel-less Personal 使用八服务完整实例快照恢复
  （edge、oc-app、kanboard、prefect-server/postgres、omnigent-server/postgres、work-automation），
  已无 OpenViking。
- 已完成：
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
