# OC 顶层文档(runbook / reference)

> ★索引自动生成★(`gen-design-index.py --ops`);现状真相在 `docs/design/`。

<!-- DOC-INDEX:START (auto, gen-design-index.py) -->
### Runbook(会再执行的操作程序)

| 文件 | 摘要 |
|---|---|
| [`bridge-setup-vps.md`](bridge-setup-vps.md) | VPS 这一端落地(夜间预备 + 晨间清单) |
| [`claude-code.md`](claude-code.md) | 接 Claude Code(第一只手) |
| [`cockpit-one-command-release.md`](cockpit-one-command-release.md) | 把核心机 + 北京机的日常发布压成一个受控命令:核心机 tools/release-cockpit.sh 同步 `one-creator/cockpit/` 到北京机并触发本地发布。 |
| [`codex-onboarding-runbook.md`](codex-onboarding-runbook.md) | Codex onboarding runbook —— Mac(核心 tailnet)上的 Codex 接入 OC:brain-mcp 注册、work-mode 物化、领卡闭环;Windows 时代实证留附录 |
| [`core-to-beijing-connectivity-runbook.md`](core-to-beijing-connectivity-runbook.md) | 新加坡核心机 → 北京暴露机 连通 runbook(避坑 + 持久化) |
| [`dify-deploy-runbook.md`](dify-deploy-runbook.md) | 北京 Dify 部署 runbook(公网产品实例 · 2c/4G · pgvector) |
| [`hand-github-cli.md`](hand-github-cli.md) | GitHub CLI(`gh`)—— 共享态 repo-ops |
| [`hand-lark.md`](hand-lark.md) | Lark / 飞书 —— 独立 MCP 服务(用户身份 + 持久化) |
| [`l3-dmz-proxy-deployment-runbook.md`](l3-dmz-proxy-deployment-runbook.md) | L3 承载机上部署 DMZ 消毒代理 + 网络单向隔离(创始人执行:需 root/网络权限) |
| [`l3-host-tailnet-onboarding-runbook.md`](l3-host-tailnet-onboarding-runbook.md) | 接入 tailnet runbook(核心私域 · tailnet-only) |
| [`notion-import.md`](notion-import.md) | 从 Notion 导入笔记 —— Hermes 脑遥控(MCP 那条腿) |
| [`partner-handbook.md`](partner-handbook.md) | Partner 手册 —— 合伙人上机 + 日常操作(OC × CC) |
| [`remote-access.md`](remote-access.md) | 哪些面允许暴露、按 ADR 0082 穿透分级怎么暴露 |
| [`resource-model-deploy-runbook.md`](resource-model-deploy-runbook.md) | tier/usage/eval 的 live 接线(ADR 0051/0052) |
| [`subscription.md`](subscription.md) | OAuth-Haiku shim |
| [`tunnel-gateway-deployment-runbook.md`](tunnel-gateway-deployment-runbook.md) | 把跨域主路从 bus 邮筒切到 tailnet 隧道:核心机打 tag:brain 只开 :8932,北京机以容器内 userspace tailscaled 加入 tailnet 做网关。含 ACL 快照/回滚与一键掐断。 |
| [`upgrading.md`](upgrading.md) | 跟进社区最新版(改钉子,不是自动) |
| [`windows-vps-build-runbook.md`](windows-vps-build-runbook.md) | 让大脑/CC 从 4 层控制这台机(传输=Tailscale B) |

### Reference(活参考:心智模型 / 机制考证)

| 文件 | 摘要 |
|---|---|
| [`abstraction-layers-overview.md`](abstraction-layers-overview.md) | 一次执行怎么被组合出来:一个常驻实例 + 五条正交轴(接入模式/profile/workspace/手/router)+ WorkMode 交点 + 记忆两层横切 |
| [`architecture-diagrams.md`](architecture-diagrams.md) | 主图 A 控制平面(唯一人面 Cockpit · 唯一写者 Brain MCP · 五资源 + Context 横切 · Master 拆解后一脑多手);主图 B 分解阶梯(WorkItem→Workflow→Task‖Card→Run,一块屏两种分辨率) |
| [`cc-codex-collab-standard.md`](cc-codex-collab-standard.md) | CC(Ubuntu)设计 ↔ Codex(Windows)执行,git 当总线、文档当契约 |
| [`env-map.md`](env-map.md) | .env 地图 —— 哪个 .env、谁读、装什么 |
| [`hermes-claude-code-pitfalls.md`](hermes-claude-code-pitfalls.md) | Hermes 环境特殊坑点 |
| [`hermes-orchestration-mechanics.md`](hermes-orchestration-mechanics.md) | Hermes 原生编排机制 —— profile 派卡 / subagent 委派 / 卡间信息流(学习文档) |
| [`inner-outer-loop-contract.md`](inner-outer-loop-contract.md) | 内外环 + run-id 一致性 |
| [`kanban-worker-discipline.md`](kanban-worker-discipline.md) | Kanban-worker 执行纪律(#2 草案)— 让'主厨边做边写'自动发生 |
| [`nesting-subagent-vs-profile.md`](nesting-subagent-vs-profile.md) | subagent vs profile / delegate vs Kanban |
| [`notebook-manager.md`](notebook-manager.md) | 旧 Notebook Manager Project/profile 的历史说明；活契约已迁入 Notebook Authority |
| [`orthogonal-layers-and-orchestration.md`](orthogonal-layers-and-orchestration.md) | 一份给'超级个体'的心智模型 |
| [`role-capability-and-decision-records.md`](role-capability-and-decision-records.md) | 角色能力 与 决策记录 —— 落地约定(谁住哪) |
| [`role-team-setup.md`](role-team-setup.md) | 把 role-team 调研变成可跑的团队 |
| [`super-team-map.md`](super-team-map.md) | 一人公司全景(L0–L6 · 权威整合版) |
| [`team-hand-layer.md`](team-hand-layer.md) | hand + config(逐域已验证的最佳实践套件,带出处) |
| [`team-references.md`](team-references.md) | Team / Reference 精选清单(权威 + 活跃,2026-06-08 调研) |
| [`workflow-playbook.md`](workflow-playbook.md) | 一人 + Hermes agent 团队怎么把项目跑起来 |
| [`workmode-pattern.md`](workmode-pattern.md) | WorkMode 模式 —— 一只手的多状态,按 Hermes profile/role 隔离 |
<!-- DOC-INDEX:END -->
