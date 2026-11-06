# OC 顶层文档(runbook / reference)

> ★索引自动生成★(`gen-design-index.py --ops`);现状真相在 `docs/design/`。

<!-- DOC-INDEX:START (auto, gen-design-index.py) -->
### Runbook(会再执行的操作程序)

| 文件 | 摘要 |
|---|---|
| [`cockpit-one-command-release.md`](cockpit-one-command-release.md) | 把核心机 + 北京机的日常发布压成一个受控命令:核心机 tools/release-cockpit.sh 同步 `one-creator/cockpit/` 到北京机并触发本地发布。 |
| [`codex-onboarding-runbook.md`](codex-onboarding-runbook.md) | 每个 OS account 一次 curl bootstrap；之后 Codex 内通过 OC App MCP Prompt 使用 OC，Client、credential、Project Binding 与 Runner 均由 Agent 管理。 |
| [`core-to-beijing-connectivity-runbook.md`](core-to-beijing-connectivity-runbook.md) | 新加坡核心机 → 北京暴露机 连通 runbook(避坑 + 持久化) |
| [`dify-deploy-runbook.md`](dify-deploy-runbook.md) | 北京 Dify 部署 runbook(公网产品实例 · 2c/4G · pgvector) |
| [`hand-lark.md`](hand-lark.md) | 维护 lark-mcp leaf、AgentGateway 路由、用户令牌续期与真实调用证据。 |
| [`l3-dmz-proxy-deployment-runbook.md`](l3-dmz-proxy-deployment-runbook.md) | L3 承载机上部署 DMZ 消毒代理 + 网络单向隔离(创始人执行:需 root/网络权限) |
| [`l3-host-tailnet-onboarding-runbook.md`](l3-host-tailnet-onboarding-runbook.md) | 接入 tailnet runbook(核心私域 · tailnet-only) |
| [`partner-handbook.md`](partner-handbook.md) | Partner 用自己的 OS 与模型账号，通过一次 OC Client bootstrap 接入唯一 OC App；以后只在 Agent 内使用 OC 命令。 |
| [`remote-access.md`](remote-access.md) | 哪些面允许暴露、按 ADR 0082 穿透分级怎么暴露 |
| [`tunnel-gateway-deployment-runbook.md`](tunnel-gateway-deployment-runbook.md) | 北京 Gateway 与 Panel 使用各自的 Tailscale sidecar 身份，分别最小访问核心机 OC App MCP 与 Human HTTP 单一门面。 |
| [`upgrading.md`](upgrading.md) | 跟进社区最新版(改钉子,不是自动) |
| [`windows-vps-build-runbook.md`](windows-vps-build-runbook.md) | 让大脑/CC 从 4 层控制这台机(传输=Tailscale B) |

### Reference(活参考:心智模型 / 机制考证)

| 文件 | 摘要 |
|---|---|
| [`cc-codex-collab-standard.md`](cc-codex-collab-standard.md) | CC(Ubuntu)设计 ↔ Codex(Windows)执行,git 当总线、文档当契约 |
| [`team-references.md`](team-references.md) | Team / Reference 精选清单(权威 + 活跃,2026-06-08 调研) |
<!-- DOC-INDEX:END -->
