# infra/ — 系统拓扑(build · compose · deploy · operate)

> 🧭 架构/现状见 [`docs/design/6-infra/infra.md`](../docs/design/6-infra/infra.md)。**本文只讲怎么用。**
<!-- design-ref: infra -->

标准对象声明在 [`core/`](core/README.md):Machine 是计算节点,Hand 是某 Engine 在某 Machine 上的
具体执行席位,Component 是 mechanism/hardware/account。逻辑 Agent 身份仍归 Team/A2A。

所有代码只经 [`api.py`](api.py) 读取声明；机械合同在 `infra-ops/`，读取模型在 `views/`，健康治理在 `governance/`，部署执行在 `deploy/`。不存在 `materialize/`。

日常管理入口是 `infra-manager`:founder 可从 Cockpit 显式“管理基建”直接调用,或用
`hermes -p infra-manager chat`。profile 读取/修改声明并调用上述分层接口；脚本只作确定性工具与 break-glass。

> ★下方全景自动生成★(`infra/views/gen_system_view.py`,勿手编)= `infra/api.py` 统一资源投影。
> 模型见 [`../docs/design/6-infra/infra.md`](../docs/design/6-infra/infra.md);体检 `infra/governance/doctor.py`。

<!-- SYSTEM-VIEW:START (auto, gen-system-view.py) -->
### L0 宿主

| 对象 | 类型 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|---|
| `cc-core` | hand | hands | ★ | infra/build/hermes-agent/Dockerfile | infra/deploy/up.sh 重建带 Claude Code overlay 的 hermes-agent |
| `codex-core` | hand | hands |  | runner/service/oc-run@.service | 在核心宿主重新执行官方 Codex 登录，再重启 oc-run@codex |
| `core-host` | machine | brain | ★ | docker-compose.yml | 按核心机部署 runbook 重建宿主与 docker compose 栈 |
| `docker-daemon` | mechanism | substrate | ★ | — | 宿主装 docker + 用户入 docker 组 |
| `hermes-core` | hand | hands | ★ | docker-compose.yml | infra/deploy/up.sh 重建 Hermes provider |
| `host-cron-doctor` | mechanism | substrate |  | infra/governance/doctor.py | crontab 加两行:0 * * * * python3 <repo>/infra/governance/doctor.py --no-alert >> /tmp/oc-doctor-refresh.log 2>&1 与 0 10 * * * python3 <repo>/infra/governance/doctor.py >> /tmp/oc-doctor.log 2>&1 |
| `host-cron-learning-heartbeat` | mechanism | learning | ★ | infra/governance/learning_heartbeat.sh | crontab 加行(ADR 0056) |
| `host-cron-notebook-backup` | mechanism | notebook |  | external/notebook/notebook-backup.sh | crontab 加行(见 docs runbook) |
| `memory-index-engine` | mechanism | brain-memory |  | brain-mcp/domains/memory/bm_engine.py | `pip install basic-memory`(需 Python ≥3.12)后 `bm sync` 重建; 或设 `OC_MEMORY_ENGINE=fs` 显式退回文件系统后端(检索降级为朴素扫描,读写不受影响)。 |
| `nginx` | mechanism | deploy |  | infra/deploy/nginx | 宿主 nginx + certbot;cp infra/deploy/nginx/*.conf 模板(见 remote-access runbook) |
| `project-declaration-drift` | mechanism | records |  | oc_app/domains/project/ops/portfolio_materialization_drift.py | 对漂移项目重跑 distribution/apply/project_context.py <slug> --hand <hand> --workdir <dir> |
| `records-substrate-drift` | mechanism | records |  | brain-mcp/offline/housekeeping/records_sweep.py | 对漂移项目重跑 domains/project/projects_registry.py ensure <slug> <workdir>(声明=推导缓存) |
| `records-sweep` | mechanism | records |  | brain-mcp/offline/housekeeping/records_sweep.py | fail 项目按 sweep 明细就地修记录;未装项目 install-context 补装 |
| `ticnote-recorder` | hardware | recording |  | team/core/skills/ticnote-api.md | 购置/找回硬件;云端账号见 ticnote-api skill |
| `usage-sweep` | mechanism | usage |  | team/governance/usage/sweep.py | crontab 加行:45 9 * * * docker exec oc-brain-mcp-orchestrator python3 /one-creator/team/governance/usage/sweep.py |

### L1 常驻栈

| 对象 | 类型 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|---|
| `activity-probe` | mechanism | execution |  | distribution/package/build_activity_probe.py | 在目标机重跑 oc activity install（脑端 distribution/.gen/releases/activity.tar.gz 需先构建） |
| `agentgateway` | mechanism | info-gateway |  | external/gateway/agentgateway/docker-compose.agentgateway.yml | docker compose -f external/gateway/agentgateway/docker-compose.agentgateway.yml up -d(up.sh 编排) |
| `brain-mcp-cockpit-bot` | mechanism | brain | ★ | docker-compose.yml | infra/deploy/up.sh |
| `brain-mcp-orchestrator` | mechanism | brain | ★ | docker-compose.yml | infra/deploy/up.sh |
| `bridge-socat-browser` | mechanism | hands |  | docker-compose.yml | infra/deploy/up.sh;IP 变了先核 Windows 端 `tailscale ip -4` |
| `bridge-socat-cu` | mechanism | hands |  | docker-compose.yml | infra/deploy/up.sh;IP 变了先核 Windows 端 `tailscale ip -4` |
| `bridge-socat-win` | mechanism | hands |  | docker-compose.yml | infra/deploy/up.sh;IP 变了先核 Windows 端 `tailscale ip -4` |
| `cli-proxy-api` | mechanism | router | ★ | docker-compose.yml | infra/deploy/up.sh |
| `cockpit-data-endpoint` | mechanism | brain |  | brain-mcp/app/http/cockpit_routes.py | 看各 adapter 是否可用(python3 brain-mcp/app/snapshot.py --selftest);brain-mcp 重启 |
| `derper` | mechanism | tailscale-relay |  | infra/compose/docker-compose.derper.yml | docker compose -f infra/compose/docker-compose.derper.yml up -d |
| `happy-relay` | mechanism | mobile-relay |  | infra/compose/docker-compose.happy.yml | docker compose -f infra/compose/docker-compose.happy.yml up -d(勿 --remove-orphans) |
| `hermes-agent` | mechanism | agent-provider | ★ | docker-compose.yml | infra/deploy/up.sh |
| `hermes-studio` | mechanism | agent-provider |  | docker-compose.yml | docker compose --profile studio up -d;需 HERMES_STUDIO_PASSWORD |
| `hermes-webui` | mechanism | agent-provider | ★ | docker-compose.yml | infra/deploy/up.sh |
| `l3-bridge` | mechanism | info-gateway |  | external/gateway/agentgateway/docker-compose.agentgateway.yml | docker compose -f external/gateway/agentgateway/docker-compose.agentgateway.yml up -d l3-bridge |
| `l3-bridge-top3` | mechanism | info-gateway |  | external/gateway/agentgateway/docker-compose.agentgateway.yml | docker compose -f external/gateway/agentgateway/docker-compose.agentgateway.yml up -d l3-bridge-top3 |
| `lark-mcp` | mechanism | info-gateway |  | docker-compose.yml | infra/deploy/up.sh |
| `n8n` | mechanism | info-gateway |  | docker-compose.yml | docker compose --profile n8n up -d;需 N8N_ENCRYPTION_KEY |
| `oc-runner-hermes` | mechanism | execution |  | docker-compose.yml | 恢复 runner/ 与独立 Runner Home；配置 Brain token/Gateway/workdir 后再显式 enabled |
| `otel-ingest` | mechanism | usage |  | docker-compose.yml | infra/deploy/up.sh |
| `playwright-mcp` | mechanism | hands |  | docker-compose.yml | infra/deploy/up.sh |
| `silverbullet` | mechanism | notebook |  | docker-compose.yml | infra/deploy/up.sh |

### L2 容器内动态

| 对象 | 类型 | 域 | 关键 | 声明处 | 恢复 |
|---|---|---|---|---|---|
| `gateway-default` | mechanism | agent-provider | ★ | — | hermes profile use default → s6 拉起(见 gateway 排障记忆) |
| `hermes-native-cron` | mechanism | agent-provider | ★ | storage://provider.hermes.home/cron/jobs.json | 恢复 Hermes provider 白名单 snapshot + restart hermes-agent |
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
| `cross-domain-audit` | mechanism | brain |  | brain-mcp/kernel/boundary/audit.py | 确认 Storage ledger.audit 可写；显式审计日志 override 仅作运维逃生 |
| `lark-credentials` | account | info-gateway |  | docker-compose.yml | 飞书开放平台重新申请 app 凭证,填入 Storage provider.hermes.home/.env |
| `memory-space` | mechanism | brain-memory | ★ | brain-mcp/domains/memory/memory_space.py | 从 Storage durable/git replica 恢复(Memory 是纯 markdown,索引可重建) |
| `model-provider-quota` | account | router |  | — | TODO(创始人补充) |
| `notebook` | mechanism | knowledge |  | notebook | 按 Notebook Authority 的 Vault backup/restore runbook 恢复 |
| `router-config` | account | router | ★ | external/router/cli-proxy-api/config.yaml | cp config.example.yaml + 填 provider key(gitignored,4 worktree 手同步) |
| `storage-custody` | mechanism | data | ★ | storage/core/layout.yaml | 按 Storage 空机恢复顺序：Git clone → DB import → Desk/provider snapshot |
| `storage-root` | mechanism | storage |  | storage/core/layout.yaml | ADR 0113 M4/M5：backup_git 单向 Git + Desk snapshot + provider policy 三通道恢复 |
<!-- SYSTEM-VIEW:END -->
