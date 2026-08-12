# workflows/mcp — workflow 的两个 MCP 面(stdio,内部)

与 workflow 引擎(`workflows/scripts/workflow.py`)同住的两个 **stdio** MCP server(由 Hermes profile 拉起,
**非 http 服务、不进 agentgateway**,同 `team/team-ops/mcp/`)。放置规则:MCP server 跟它 wrap 的子系统同住;
`external/mcp/` 只放通向外部/第三方服务的连接器。

## 两个对称面
| 文件 | MCP | profile | 干什么 |
|---|---|---|---|
| `server.py` | **oc-workflows** | info-interaction-officer | **跑**(消费):每个可路由 workflow → 一个 typed 工具 |
| `ops_server.py` | **workflow-ops** | workflow-builder | **管**(建设):wrap workflow.py 子命令(对称 team-ops) |

## oc-workflows(跑)
- **每个可路由 workflow → 一个独立 typed 工具**(名=workflow 名,description=模板顶层 `description`+入参)
  → LLM 在工具列表里按描述一步选中(路由面=description)。
- **选择性投影(用已有 `trigger.type`)**:只投 `event`/`manual`;`cron` 流(weekly)不投(仍 list/run/cron 可达)。
- `run_workflow(name, inputs, run_id?)` = dispatch 原语/逃生口；真跑通过 Brain MCP，`board` 已拒绝；
  `list_workflows()` = 自省。

## workflow-ops(管)
`wf_list` / `wf_show` / `wf_validate` / `wf_run(dry)` / `wf_catalog_json` —— list/show/validate/dry 复用
`workflow.py`；`dry=false` 通过 Brain MCP 创建 WorkItem/root graph。authoring 走直接编辑 `workflows/*.yaml`。

## 注册(as-code,自动物化)
两者在 `team/core/catalog.yaml` 登记为 `transport: stdio` + `endpoint: python3 /one-creator/workflows/mcp/<x>.py`,
经 roster bind(oc-workflows→info-interaction-officer / workflow-ops→workflow-builder)+ gen-profiles 物化成
profile `config.yaml` 的 `mcp_servers`(stdio command),install-team 部署。**无独立容器**。

## 自检
`python3 workflows/mcp/selftest_workflows.py`(投影选择性 + 委托 + 引擎 smoke;本机无 mcp 包时跳过装配验证)。

底座复用 `workflows/scripts/workflow.py`(不复制引擎)；只读/校验走本地 subprocess，真跑由
`workflow_trigger.py → Brain work_workflow_start` 越过正确的 Custody 边界。业务边界归 WorkItem，
Card/DAG 归 Backlog，lease/run-event 归 `oc.db`，Hermes 只作为触发 Provider 与可选执行 Hand。
