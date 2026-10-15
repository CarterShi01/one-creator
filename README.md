# One Creator

One Creator 把人的项目管理与多机器 Agent 执行连接起来，同时让每种状态只由一个系统负责。

当前产品里程碑是 [v3.0.0](docs/releases/v3.0.0.md)：OC 已经与日常使用的 Agent 完成真实端到端
接入，并通过首轮 OC 功能实用测试。后续版本进入持续使用、反馈和打磨阶段。

## 当前模型

```text
Project
  └─ Kanboard Task / DAG       工作内容、依赖、状态、完成权威
       └─ Prefect flow run     调度、重试、超时、暂停与恢复
            └─ Omnigent Session
                               Agent、Host、Harness、现场与模型用量
```

OC App 不再维护 WorkItem、WorkPlan、Execution 或自研 Runner。它只负责：

- Project、身份、权限、Goal、Team、Memory 等 OC 业务能力；
- Project 与 Kanboard board 的作用域约束；
- Task ↔ Prefect attempt ↔ Omnigent Session 的引用关联；
- Cockpit 和 Agent 所需的薄 API / MCP 能力。

## 目录

| 目录 | 职责 |
| --- | --- |
| `oc_app/` | OC 业务模块、HTTP/MCP 适配器和 Object DB 引用关系 |
| `automation/` | Prefect Task 自动化 flow 与生产组合 |
| `hands/` | Omnigent Provider、Host/Harness/Session 清单和 Task-Session 关联 |
| `cockpit/` | Panel BFF 与 Web 界面；Project 内展示 Task 看板和 DAG |
| `hermes/` | Resident Hermes 集成，不拥有 Task 或自动化状态 |
| `distribution/` | Claude Code、Codex、Hermes 等客户端 managed-unit 分发 |
| `storage/` | OC 自有数据的路径、介质、备份与恢复边界 |
| `ops/` | Compose、环境声明、部署和观察工具 |
| `substrate/` | Machine、推理路由和工具访问底座 |
| `docs/` | 当前设计、ADR、runbook 和历史材料 |

## 自动任务

Kanboard Task 选择 `execution.mode=automatic` 和 `lane_ref`。Project Automation Policy 决定 Project
是否进入中心 dispatcher；Automation Lane 固定 registered Omnigent Agent 与逻辑 placement selector。
部署配置再把 selector 解析为 Omnigent Host 与绝对 workspace，这些机器路径不会写回 Kanboard。

```bash
export OC_AUTOMATION_PLACEMENTS_JSON='{"beijing":{"provider_host_ref":"<host-id>","workspace":"/workspace"}}'
docker compose --profile work-v1 up -d oc-kanboard oc-prefect oc-work-automation
```

服务启动后在 Cockpit「运行中心」创建并 probe Lane，确认 Agent/Host ready 后启用 Lane 和对应 Project
Policy。Resident worker 只读持久化 Policy，不读取环境变量 Project allow-list。

完成判定以 Omnigent 为准：Session 回到 `idle` 且已有模型用量，才把 Task 移到 `done`；`failed` 会阻塞 Task，elicitation 会暂停 Prefect 等待人工处理。OC 不复制 transcript 或 Session 生命周期。

## 验证

```bash
.venv/bin/python ops/source_manager.py prepare --id contexture
CONTEXTURE_SRC="$(.venv/bin/python ops/source_manager.py path --id contexture)"
export PYTHONPATH="$CONTEXTURE_SRC:."
.venv/bin/python tools/verification/check_domain_layout.py
.venv/bin/python tools/verification/check_oc_app_module_contracts.py
.venv/bin/python tools/verification/check_repository_hygiene.py
bash storage/storage-ops/run-selftests.sh
```

`CONTEXTURE_SRC` 必须指向经过仓库补丁物化的 content-addressed 构建源；直接使用
`vendor/contexture` 或 `.venv` 中未打补丁的基础包会缺少 OC 使用的扩展合同。

Cockpit 与其他模块各自还有就近的 build/selftest。生产发布前应同时跑离线门禁和 Kanboard → Prefect → Omnigent 的真实模型回归。

## 设计入口

- [系统拓扑](docs/design/00-system/topology.md)
- [工作模块](docs/design/20-modules/work.md)
- [数据权威](docs/design/60-data/authorities.md)
- [Omnigent 运行权威 runbook](docs/runbooks/omnigent-runtime-authority.md)
