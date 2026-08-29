# Infra — 系统跑在什么之上

> ★下方全景自动生成★(`assets/views/gen_system_view.py`,勿手编)= 声明投影。
> 模型见 [`docs/design/70-operations/operations.md`](../design/70-operations/operations.md);体检 `ops/observe/doctor.py`。

<!-- SYSTEM-VIEW:START (auto, gen-system-view.py) -->
### L0 宿主

| 对象 | 类型 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|---|
| `cc-core` | hand | hands | ★ | hermes/build/agent/Dockerfile | ops/deploy/up.sh 重建带 Claude Code overlay 的 hermes-agent |
| `codex-core` | hand | hands |  | hands/runner/service/oc-run@.service | 在核心宿主重新执行官方 Codex 登录，再重启 oc-run@codex |
| `core-host` | machine | brain | ★ | ops/compose/stack.yml | 按核心机部署 runbook 重建宿主与 docker compose 栈 |
| `docker-daemon` | mechanism | substrate | ★ | — | 宿主装 docker + 用户入 docker 组 |
| `hermes-core` | hand | hands | ★ | ops/compose/stack.yml | ops/deploy/up.sh 重建 Hermes provider |
| `host-cron-doctor` | mechanism | substrate |  | ops/observe/doctor.py | crontab 加两行:0 * * * * python3 <repo>/ops/observe/doctor.py --no-alert >> /tmp/oc-doctor-refresh.log 2>&1 与 0 10 * * * python3 <repo>/ops/observe/doctor.py >> /tmp/oc-doctor.log 2>&1 |
| `host-cron-learning-heartbeat` | mechanism | learning | ★ | storage/storage-ops/learning_heartbeat.sh | python3 ops/deploy/reconcile_host_cron.py |
| `host-cron-notebook-backup` | mechanism | notebook |  | storage/storage-ops/notebook-backup.sh | crontab 加行(见 docs runbook) |
| `nginx` | mechanism | deploy |  | ops/host/nginx | 宿主 nginx + certbot;cp ops/host/nginx/*.conf 模板(见 remote-access runbook) |
| `usage-sweep` | mechanism | usage |  | oc_app/hosts/workers/team_usage.py | python3 ops/deploy/reconcile_host_cron.py |

### L1 常驻栈

| 对象 | 类型 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|---|
| `activity-probe` | mechanism | execution |  | distribution/package/build_activity_probe.py | 在目标机重跑 oc activity install（脑端 distribution/.gen/releases/activity.tar.gz 需先构建） |
| `agentgateway` | mechanism | info-gateway |  | substrate/tool_access/gateway/docker-compose.agentgateway.yml | docker compose -f substrate/tool_access/gateway/docker-compose.agentgateway.yml up -d(up.sh 编排) |
| `bridge-socat-browser` | mechanism | hands |  | hands/remote_access/bridges/compose.yaml | ops/deploy/up.sh;IP 变了先核 Windows 端 `tailscale ip -4` |
| `bridge-socat-cu` | mechanism | hands |  | hands/remote_access/bridges/compose.yaml | ops/deploy/up.sh;IP 变了先核 Windows 端 `tailscale ip -4` |
| `bridge-socat-win` | mechanism | hands |  | hands/remote_access/bridges/compose.yaml | ops/deploy/up.sh;IP 变了先核 Windows 端 `tailscale ip -4` |
| `cli-proxy-api` | mechanism | router | ★ | substrate/inference/router/compose.yaml | ops/deploy/up.sh |
| `derper` | mechanism | tailscale-relay |  | substrate/connectivity/derp/docker-compose.yml | docker compose -f substrate/connectivity/derp/docker-compose.yml up -d |
| `happy-relay` | mechanism | mobile-relay |  | hands/remote_access/happy/docker-compose.yml | docker compose -f hands/remote_access/happy/docker-compose.yml up -d |
| `hermes-agent` | mechanism | agent-provider | ★ | hermes/runtime/compose.yaml | ops/deploy/up.sh |
| `hermes-provider` | mechanism | agent-provider |  | hermes/runtime/compose.yaml | ops/deploy/up.sh |
| `hermes-schedule` | mechanism | agent-provider | ★ | hermes/runtime/compose.yaml | ops/deploy/up.sh; verify /health then OC App Schedule smoke |
| `hermes-studio` | mechanism | agent-provider |  | hermes/surfaces/studio/compose.yaml | docker compose --profile studio up -d;需 HERMES_STUDIO_PASSWORD |
| `hermes-webui` | mechanism | agent-provider | ★ | hermes/runtime/compose.yaml | ops/deploy/up.sh |
| `l3-bridge` | mechanism | info-gateway |  | substrate/tool_access/gateway/docker-compose.agentgateway.yml | docker compose -f substrate/tool_access/gateway/docker-compose.agentgateway.yml up -d l3-bridge |
| `l3-bridge-top3` | mechanism | info-gateway |  | substrate/tool_access/gateway/docker-compose.agentgateway.yml | docker compose -f substrate/tool_access/gateway/docker-compose.agentgateway.yml up -d l3-bridge-top3 |
| `lark-mcp` | mechanism | info-gateway |  | substrate/tool_access/providers/lark/compose.yaml | ops/deploy/up.sh |
| `n8n` | mechanism | info-gateway |  | experimental/automation/n8n/compose.yaml | docker compose --profile n8n up -d;需 N8N_ENCRYPTION_KEY |
| `oc-app` | mechanism | application | ★ | oc_app/runtime/compose.yaml | ops/deploy/up.sh |
| `oc-architecture` | mechanism | generated |  | oc_app/runtime/compose.yaml | reconcile owner runtime fragment |
| `oc-kanboard` | mechanism | generated |  | oc_app/modules/work_plan/providers/kanboard/compose.yaml | reconcile owner runtime fragment |
| `oc-prefect` | mechanism | generated |  | hands/runner/compose.yaml | reconcile owner runtime fragment |
| `oc-runner-hermes` | mechanism | execution |  | hands/runner/compose.yaml | 恢复 hands/runner 与独立 Runner Home；配置 OC App token/Gateway/workdir 后再显式 enabled |
| `omnigent-postgres` | mechanism | generated |  | hands/providers/omnigent/compose.yaml | reconcile owner runtime fragment |
| `omnigent-server` | mechanism | generated |  | hands/providers/omnigent/compose.yaml | reconcile owner runtime fragment |
| `otel-ingest` | mechanism | usage |  | substrate/observability/telemetry_ingest/compose.yaml | ops/deploy/up.sh |
| `playwright-mcp` | mechanism | hands |  | substrate/tool_access/providers/playwright/compose.yaml | ops/deploy/up.sh |
| `silverbullet` | mechanism | notebook |  | oc_app/modules/notebook/providers/silverbullet/compose.yaml | ops/deploy/up.sh |

### L2 容器内动态

| 对象 | 类型 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|---|
| `gateway-default` | mechanism | agent-provider | ★ | — | hermes profile use default → s6 拉起(见 gateway 排障记忆) |
| `hermes-native-cron` | mechanism | agent-provider | ★ | hermes/scheduling/system_jobs/jobs.json | ops/deploy/up.sh(以宿主 UID reconcile manifest 到 Provider Home) |
| `storage-catalog` | mechanism | storage | ★ | storage/core/layout.yaml | 从主仓恢复 storage/ 并运行 validate_layout.py |

### L3 跨机节点

| 对象 | 类型 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|---|
| `beijing-public-host` | machine | dmz |  | docs/tunnel-gateway-deployment-runbook.md | 按 docs/tunnel-gateway-deployment-runbook.md 的北京机步骤重建 |
| `codex-windows-dev` | hand | hands |  | docs/codex-onboarding-runbook.md | 按 docs/codex-onboarding-runbook.md 安装并在本机重新登录 |
| `codex-windows-vps` | hand | hands |  | docs/windows-vps-build-runbook.md | 按 docs/windows-vps-build-runbook.md 重建 Codex 与 Windows 工具登录态 |
| `l3-host` | machine | dmz |  | docs/l3-host-tailnet-onboarding-runbook.md | docs/l3-host-tailnet-onboarding-runbook + l3-dmz-proxy-deployment-runbook |
| `windows-dev` | machine | hands |  | docs/codex-onboarding-runbook.md | 按 docs/codex-onboarding-runbook.md 重建本地开发环境 |
| `windows-vps` | machine | hands |  | docs/windows-vps-build-runbook.md | 按 docs/windows-vps-build-runbook.md 重建 |

### L4 数据/状态

| 对象 | 类型 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|---|
| `lark-credentials` | account | info-gateway |  | ops/compose/stack.yml | 飞书开放平台重新申请 app 凭证,填入 Storage provider.hermes.home/.env |
| `memory-space` | mechanism | application-memory | ★ | oc_app/modules/memory/adapters/markdown_repository.py | 从 Storage durable/git replica 恢复(Memory 是纯 markdown,索引可重建) |
| `notebook` | mechanism | knowledge |  | oc_app/modules/notebook/providers/silverbullet/runtime.yaml | 按 Notebook Authority 的 Vault backup/restore runbook 恢复 |
| `router-config` | account | router | ★ | substrate/inference/router/config.yaml | cp config.example.yaml + 填 provider key(gitignored,4 worktree 手同步) |
| `storage-custody` | mechanism | data | ★ | storage/core/layout.yaml | 按 Storage 空机恢复顺序：Git clone → DB import → Desk/provider snapshot |
| `storage-root` | mechanism | storage |  | storage/core/layout.yaml | ADR 0113 M4/M5：backup_git 单向 Git + Desk snapshot + provider policy 三通道恢复 |
<!-- SYSTEM-VIEW:END -->
