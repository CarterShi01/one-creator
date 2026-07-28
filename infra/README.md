# infra/ — 系统拓扑(build · compose · deploy · operate)

> ★全景自动生成★(`infra/ops/gen-system-view.py`,勿手编)= `system.yaml` 投影。
> 模型见 [`../docs/design/system-topology.md`](../docs/design/system-topology.md);体检 `infra/ops/doctor.py`。

<!-- SYSTEM-VIEW:START (auto, gen-system-view.py) -->
### L0 宿主

| 组件 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|
| `docker-daemon` | substrate | ★ | — | 宿主装 docker + 用户入 docker 组 |
| `host-cron-doctor` | substrate |  | infra/ops/doctor.py | crontab 加两行:0 * * * * python3 <repo>/infra/ops/doctor.py --no-alert >> /tmp/oc-doctor-refresh.log 2>&1 与 0 10 * * * python3 <repo>/infra/ops/doctor.py >> /tmp/oc-doctor.log 2>&1 |
| `host-cron-learning-heartbeat` | learning | ★ | infra/ops/learning-heartbeat.sh | crontab 加行(ADR 0056) |
| `host-cron-notebook-backup` | notebook |  | external/notebook/notebook-backup.sh | crontab 加行(见 docs runbook) |
| `nginx` | deploy |  | infra/deploy/nginx | 宿主 nginx + certbot;cp infra/deploy/nginx/*.conf 模板(见 remote-access runbook) |
| `project-declaration-drift` | records |  | project/materialize/compile/apply.py | 对漂移项目重跑 project/materialize/compile/apply.py <slug> --hand <hand> --workdir <dir> |
| `records-substrate-drift` | records |  | brain-mcp/registry/records_sweep.py | 对漂移项目重跑 projects_registry.py ensure <slug> <workdir>(声明=推导缓存) |
| `records-sweep` | records |  | brain-mcp/registry/records_sweep.py | fail 项目按 sweep 明细就地修记录;未装项目 install-records 补装 |
| `ticnote-recorder` | recording |  | team/core/skills/ticnote-api.md | 购置/找回硬件;云端账号见 ticnote-api skill |
| `usage-sweep` | usage |  | team/team-ops/usage/sweep.py | crontab 加行:45 9 * * * docker exec oc-hermes-agent python3 <repo>/team/team-ops/usage/sweep.py |

### L1 常驻栈

| 组件 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|
| `agentgateway` | info-gateway |  | external/gateway/agentgateway/docker-compose.agentgateway.yml | docker compose -f external/gateway/agentgateway/docker-compose.agentgateway.yml up -d(up.sh 编排) |
| `brain-mcp` | brain | ★ | docker-compose.yml | infra/ops/up.sh |
| `brain-mcp-orchestrator` | brain | ★ | docker-compose.yml | infra/ops/up.sh |
| `cli-proxy-api` | router | ★ | docker-compose.yml | infra/ops/up.sh |
| `cockpit-data-endpoint` | brain |  | brain-mcp/serve/cockpit_routes.py | 看各 adapter 是否可用(python3 brain-mcp/projection/snapshot.py --selftest);brain-mcp 重启 |
| `derper` | tailscale-relay |  | infra/compose/docker-compose.derper.yml | docker compose -f infra/compose/docker-compose.derper.yml up -d |
| `happy-relay` | mobile-relay |  | infra/compose/docker-compose.happy.yml | docker compose -f infra/compose/docker-compose.happy.yml up -d(勿 --remove-orphans) |
| `hermes-agent` | brain | ★ | docker-compose.yml | infra/ops/up.sh |
| `hermes-kanban` | kanban |  | infra/system.yaml | 恢复 hermes-agent + kanban-db + hermes-webui;本项无独立服务 |
| `hermes-webui` | kanban | ★ | docker-compose.yml | infra/ops/up.sh |
| `lark-mcp` | info-gateway |  | docker-compose.yml | infra/ops/up.sh |
| `otel-ingest` | usage |  | docker-compose.yml | infra/ops/up.sh |
| `playwright-mcp` | hands |  | docker-compose.yml | infra/ops/up.sh |
| `silverbullet` | notebook |  | docker-compose.yml | infra/ops/up.sh |

### L2 容器内动态

| 组件 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|
| `gateway-default` | brain | ★ | — | hermes profile use default → s6 拉起(见 gateway 排障记忆) |
| `hermes-cron-run-records` | records |  | brain-mcp/bridge/housekeeping/housekeeping_tick.py + hermes-home/cron/jobs.json | docker exec oc-hermes-agent hermes cron create --schedule "*/5 * * * *" --no-agent --script "python3 /one-creator/brain-mcp/bridge/housekeeping/housekeeping_tick.py" |
| `hermes-native-cron` | brain | ★ | hermes-home/cron/jobs.json | jobs.json 随 hermes-home 恢复 + restart hermes-agent |

### L3 跨机节点

| 组件 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|
| `beijing-public-host` | dmz |  | — | TODO(创始人补充 runbook) |
| `cc-hand` | hands | ★ | team/core/hands.yaml | 见 team/core/hands.yaml claude-code 段 onboarding |
| `codex-hand` | hands |  | team/core/hands.yaml | 见 team/core/hands.yaml codex 段 onboarding |
| `l3-host` | dmz |  | — | docs/l3-host-tailnet-onboarding-runbook + l3-dmz-proxy-deployment-runbook |
| `windows-vps` | hands |  | — | docs/windows-vps-build-runbook |

### L4 数据/状态

| 组件 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|
| `brain-task-store` | brain |  | brain-mcp/native/task/task_store.py | python3 brain-mcp/native/task/task_backup.py --restore <backup> --overwrite |
| `cross-domain-audit` | brain |  | brain-mcp/gate/audit.py | 确认 HERMES_HOME 可写;OC_AUDIT_LOG 可覆盖落点 |
| `hermes-home` | brain-memory | ★ | hermes-home | git clone one-creator-notebook 恢复(记忆/skill/profile/cron) |
| `kanban-db` | kanban | ★ | hermes-home/kanban.db | ❌ 无备份:盘坏=看板/卡/事件蒸发(记忆/skill 不受影响)。TODO: docs/TODO.md#基础设施 |
| `lark-credentials` | info-gateway |  | docker-compose.yml | 飞书开放平台重新申请 app 凭证,填入 hermes-home/.env |
| `model-provider-quota` | router |  | — | TODO(创始人补充) |
| `notebook` | knowledge |  | notebook | notebook-manager repo 恢复 |
| `router-config` | router | ★ | external/router/cli-proxy-api/config.yaml | cp config.example.yaml + 填 provider key(gitignored,4 worktree 手同步) |
<!-- SYSTEM-VIEW:END -->
