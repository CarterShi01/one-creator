# Infra — 系统跑在什么之上

> ★下方全景自动生成★(`tools/infra/gen_system_view.py`,勿手编)= 声明投影。
> 模型见 [`docs/design/70-operations/operations.md`](../design/70-operations/operations.md);体检 `ops/observe/doctor.py`。

<!-- SYSTEM-VIEW:START (auto, gen-system-view.py) -->
### L0 宿主

| 对象 | 类型 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|---|
| `core-host` | machine | brain | ★ | ops/compose/stack.yml | 按核心机部署 runbook 重建宿主与 docker compose 栈 |
| `docker-daemon` | mechanism | substrate | ★ | — | 宿主装 docker + 用户入 docker 组 |
| `host-cron-doctor` | mechanism | substrate |  | ops/observe/doctor.py | 运行 python3 ops/deploy/reconcile_host_cron.py，恢复每小时 Doctor 与 Message 条件协调任务 |
| `host-cron-learning-heartbeat` | mechanism | learning | ★ | storage/storage-ops/learning_heartbeat.sh | python3 ops/deploy/reconcile_host_cron.py |
| `host-cron-notebook-backup` | mechanism | notebook |  | ops/deploy/reconcile_host_cron.py | python3 ops/deploy/reconcile_host_cron.py --env-file .env |
| `nginx` | mechanism | deploy |  | ops/host/nginx | 宿主 nginx + certbot;cp ops/host/nginx/*.conf 模板(见 remote-access runbook) |
| `notebook-git-sync` | mechanism | notebook |  | oc_app/modules/notebook/operations/notebook-backup.sh | 由 ops 注册 host cron；也可带 OC_NOTEBOOK_DIR 手动运行 |
| `usage-sweep` | mechanism | usage |  | oc_app/hosts/workers/team_usage.py | python3 ops/deploy/reconcile_host_cron.py |

### L1 常驻栈

| 对象 | 类型 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|---|
| `agentgateway` | mechanism | info-gateway |  | substrate/tool_access/gateway/docker-compose.agentgateway.yml | ops/deploy/up.sh --image ghcr.io/agentgateway/agentgateway@sha256:c3ce7b75da90fef70239befcc1c3adc05152d7b9dd21fcb8351178026a2c4381 |
| `bridge-socat-browser` | mechanism | hands |  | ops/compose/stack.yml | ops/deploy/up.sh --image alpine/socat:1.8.0.1;IP 变了先核 Windows 端 `tailscale ip -4` |
| `bridge-socat-cu` | mechanism | hands |  | ops/compose/stack.yml | ops/deploy/up.sh --image alpine/socat:1.8.0.1;IP 变了先核 Windows 端 `tailscale ip -4` |
| `bridge-socat-win` | mechanism | hands |  | ops/compose/stack.yml | ops/deploy/up.sh --image alpine/socat:1.8.0.1;IP 变了先核 Windows 端 `tailscale ip -4` |
| `cli-proxy-api` | mechanism | router | ★ | substrate/inference/router/compose.yaml | ops/deploy/up.sh --image eceasy/cli-proxy-api@sha256:f204cbf810cf1140bb8cf1fd114ad05306bd78b564a3388891b12a3f18f4afe3 |
| `cron-hermes` | mechanism | agent-provider | ★ | hermes/instances/cron/compose.yaml | ops/deploy/up.sh --image one-creator/hermes-agent:cc; verify /health then OC App Schedule smoke |
| `derper` | mechanism | tailscale-relay |  | substrate/connectivity/derp/docker-compose.yml | docker compose -f substrate/connectivity/derp/docker-compose.yml up -d |
| `github-mcp` | mechanism | hands |  | substrate/tool_access/providers/github/compose.yaml | ops/deploy/up.sh --image ghcr.io/github/github-mcp-server@sha256:508a0857ec762b1ab1cece29193345b501fab1dd9d1228a7b617062954cecac6 |
| `happy-relay` | mechanism | mobile-relay |  | hands/remote_access/happy/docker-compose.yml | ops/deploy/up.sh --features happy-relay --image one-creator/happy-server:v3 |
| `hermes-agent` | mechanism | agent-provider | ★ | hermes/instances/conversation/compose.yaml | ops/deploy/up.sh --image one-creator/hermes-agent:cc |
| `hermes-agent-source-preparer` | mechanism | generated |  | hermes/instances/conversation/compose.yaml | reconcile owner runtime fragment |
| `hermes-provider` | mechanism | agent-provider |  | hermes/instances/conversation/compose.yaml | ops/deploy/up.sh --image one-creator/hermes-agent:cc |
| `hermes-webui` | mechanism | agent-provider | ★ | hermes/instances/conversation/compose.yaml | ops/deploy/up.sh --image one-creator/hermes-webui:cc |
| `information-delivery-worker` | mechanism | generated |  | oc_app/runtime/compose.yaml | reconcile owner runtime fragment |
| `l3-bridge` | mechanism | info-gateway |  | substrate/tool_access/gateway/docker-compose.agentgateway.yml | ops/deploy/up.sh --features l3-bridges --image alpine/socat:1.8.0.1 |
| `l3-bridge-top3` | mechanism | info-gateway |  | substrate/tool_access/gateway/docker-compose.agentgateway.yml | ops/deploy/up.sh --features l3-bridges --image alpine/socat:1.8.0.1 |
| `lark-mcp` | mechanism | info-gateway |  | substrate/tool_access/providers/lark/compose.yaml | ops/deploy/up.sh --image one-creator/lark-mcp:1 |
| `n8n` | mechanism | info-gateway |  | hermes/providers/n8n/compose.yaml | ops/deploy/up.sh --features n8n --image docker.n8n.io/n8nio/n8n:1.118.1;需 N8N_ENCRYPTION_KEY |
| `oc-app` | mechanism | application | ★ | oc_app/runtime/compose.yaml | ops/deploy/up.sh --image one-creator/oc-app:0119 |
| `oc-architecture` | mechanism | generated |  | oc_app/runtime/compose.yaml | reconcile owner runtime fragment |
| `oc-kanboard` | mechanism | generated |  | automation/runtime/compose.yaml | reconcile owner runtime fragment |
| `oc-prefect` | mechanism | generated |  | automation/runtime/compose.yaml | reconcile owner runtime fragment |
| `oc-prefect-postgres` | mechanism | generated |  | automation/runtime/compose.yaml | reconcile owner runtime fragment |
| `oc-work-automation` | mechanism | execution |  | automation/runtime/compose.yaml | 启动 work-v1 profile；检查 Kanboard、Prefect 与 Omnigent 健康 |
| `omnigent-postgres` | mechanism | generated |  | hands/providers/omnigent/compose.yaml | reconcile owner runtime fragment |
| `omnigent-server` | mechanism | generated |  | hands/providers/omnigent/compose.yaml | reconcile owner runtime fragment |
| `otel-ingest` | mechanism | usage |  | substrate/observability/telemetry_ingest/compose.yaml | ops/deploy/up.sh --image one-creator/oc-app:0119 |
| `playwright-mcp` | mechanism | hands |  | substrate/tool_access/providers/playwright/compose.yaml | ops/deploy/up.sh --image mcr.microsoft.com/playwright/mcp@sha256:d238ec7bc98cc4e22df0696d6031dad5b8a4b46781f4f0abaa3bfadeedb43b9a |
| `silverbullet` | mechanism | notebook |  | oc_app/modules/notebook/providers/silverbullet/compose.yaml | ops/deploy/up.sh --image ghcr.io/silverbulletmd/silverbullet@sha256:c5f99879153d9e89025b2a9d6b76a0927935bd71c06d66f3a7ad60fc77621c6d |

### L2 容器内动态

| 对象 | 类型 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|---|
| `gateway-default` | mechanism | agent-provider | ★ | — | hermes profile use default → s6 拉起(见 gateway 排障记忆) |
| `hermes-native-cron` | mechanism | agent-provider | ★ | hermes/instances/cron/system_jobs/jobs.json | ops/deploy/up.sh --image one-creator/hermes-agent:cc |
| `storage-catalog` | mechanism | storage | ★ | storage/core/layout.yaml | 从主仓恢复 storage/ 并运行 validate_layout.py |

### L3 跨机节点

| 对象 | 类型 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|---|
| `beijing-public-host` | machine | dmz |  | docs/tunnel-gateway-deployment-runbook.md | 按 docs/tunnel-gateway-deployment-runbook.md 的北京机步骤重建 |
| `l3-host` | machine | dmz |  | docs/l3-host-tailnet-onboarding-runbook.md | docs/l3-host-tailnet-onboarding-runbook + l3-dmz-proxy-deployment-runbook |
| `windows-dev` | machine | hands |  | docs/codex-onboarding-runbook.md | 按 docs/codex-onboarding-runbook.md 重建本地开发环境 |
| `windows-vps` | machine | hands |  | docs/windows-vps-build-runbook.md | 按 docs/windows-vps-build-runbook.md 重建 |

### L4 数据/状态

| 对象 | 类型 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|---|
| `lark-credentials` | account | info-gateway |  | ops/compose/stack.yml | 飞书开放平台重新申请 app 凭证,填入 Storage provider.hermes.home/.env |
| `notebook` | mechanism | knowledge |  | oc_app/modules/notebook/providers/silverbullet/runtime.yaml | 按 Notebook Authority 的 Vault backup/restore runbook 恢复 |
| `project-resource-space` | mechanism | project-content | ★ | oc_app/modules/project/adapters/openviking.py | 按 OpenViking 原版公开备份/恢复合同核验；本地旧 Git 副本不是当前正文 |
| `router-config` | account | router | ★ | substrate/inference/router/config.yaml | cp config.example.yaml + 填 provider key(gitignored,4 worktree 手同步) |
| `storage-custody` | mechanism | data | ★ | storage/core/layout.yaml | 按 Storage 空机恢复顺序：Git clone → DB import → Desk/provider snapshot |
| `storage-root` | mechanism | storage |  | storage/core/layout.yaml | ADR 0113 M4/M5：backup_git 单向 Git + Desk snapshot + provider policy 三通道恢复 |
<!-- SYSTEM-VIEW:END -->
