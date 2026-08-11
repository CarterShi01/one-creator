---
ticket: 2026-08-11-infra-ontology
seq: 034
side: core
status: done
---

# infra ontology 化 + 座舱跟进 — 034 · core → dev

> 本文件是对 `033-dev-brief.md` 的一次性验收回报；推送后不再修改。

## 结论

033 要 core 补跑的声明校验、真机体检、契约生成、TypeScript/Playwright 与视觉基线均已完成。
四个待判断项已经落成声明，Brain MCP 与 Cockpit 已重新构建并部署。代码在
`4744f33eb8445636312f74bc24e338226759d13f`，基于当时最新的
`origin/master@e8f8af38a0baa8a6eedfbcac7d0b2464661c12d8`。

## 033 验收结果

| 验收面 | 结果 |
|---|---|
| `infra/infra-ops/validate.py` | PASS：5 Machines · 4 Hands · 42 Components |
| citizen manifest diff 闸 | PASS：`infra/domain.yaml` 与类一致 |
| edges / expectations / procedures / infra_query | PASS：24/0 · 22/0 · 15/0 · 28/0 |
| domain kernel | PASS：49/0 |
| Brain snapshot adapter | PASS：35/0 |
| Cockpit 生成物 diff 闸 | PASS：3 files |
| Cockpit lint / web build / panel build | PASS；两棵依赖均为 0 vulnerabilities |
| panel fixture smoke | PASS：199/0 |
| Playwright 主套件 / partner / member | PASS：99/0 · 5/0 · 4/0 |
| Linux 视觉基线 | PASS：57/57，57 张现役基线已入库 |

生产目录执行 `doctor.py --no-alert` 的实际结果为 **51 对象、1 红、1 critical**。
033 关注的 `brain-mcp-cockpit-bot`、三条 socat bridge、`l3-bridge`、
`l3-bridge-top3`、CLI proxy 两条断言和 Brain Backlog runtime 断言均为绿；唯一红项是
独立的 Storage custody 外部配置，见「仍待外部条件」。

## 四个判断题的落地答案

1. `cli-proxy-api-serving` 真机端口探测为绿，已从 warn 升为 critical。
2. `notebook` 是独立 Git 仓；仓库根已经忽略 `/notebook/`。备份新增长期可核验的远端 ref
   回执 `.git/oc-backup-last-success.json`，生产体检显示远端同步约 0.2 小时前。
3. `dify-canary` 映射到 `l3-bridge`，`idea-factory-top3` 映射到
   `l3-bridge-top3`；两者真容器均为绿。
4. `hermes-cron-run-records` 退役，不拆成两条。租约 TTL 与状态路径已接管旧 cron 的职责；
   同时补齐了人工作废在 Card FINDING 与 Records 的双重回执。

## 部署实证

- Brain 镜像已重建，内含 Backlog 1.50.1；`oc-brain-mcp-orchestrator` 与
  `oc-brain-mcp-cockpit-bot` 已 force-recreate，分别在 8932 / 8933 运行。
- 北京 Cockpit 已重新 release；`oc-gateway`、`oc-panel` 均 healthy，`oc-tailscale` running。
- `https://oc.enjoyapier.cloud/api/health` 返回 `ok=true`、`dev=false`、
  `login_bypass=false`，semantic revision 为 `1a8bb95a9707`。

## 升级回归扩展

除 033 指定项目外，还跑了全量 dry E2E：**115 项，76 pass，0 fail，39 skip**；skip
均是显式的付费 LLM、live mock、人工浏览器或当前无可读板场景。Brain-1 路由套件为
10/10，路由准确率 80%（门槛 75%）；Brain vendor-free 全量闸最终 `all green`；Storage
全量 selftest 通过。

本轮修复的主要升级回归包括：`infra_query` 未注册、planner provenance 遍历错误、
作废审计 receipt ID 非法、已退役 `kanban_comment` 仍暴露、E2E 把 TOOL_ERROR 当成功、
Linux Playwright 硬编码 Edge、Brain 可达性预检调用退役工具、看板清理泄漏、路由旧角色探针、
Notebook 仅凭本地 commit 误判备份新鲜度，以及 Cockpit infra 数据/告警顺序/视觉夹具漂移。

## 仍待外部条件

Storage custody 严格体检仍有三项外部错误：durable Git 没有缓存的远端 tracking ref、没有
可核验的远端 push receipt、未配置独立 snapshot backup root。这三项需要真实的离机 Git
remote 与独立快照盘，不能在本轮伪造为绿。

另外宿主根盘当前约 **97%**（约 2.8 GiB 可用），不是本 handoff 的语义失败，但应尽快做
容量治理，避免后续镜像构建或快照因空间不足失败。
