# OC 文档入口

同一个当前系统，按读者问题逐层深入：

| 层 | 入口 | 回答 |
|---|---|---|
| 全景 | [仓库 README](../README.md) | OC 是什么，边界在哪里，怎样获得 |
| 产品 | [Product](product/README.md) | 为谁服务，当前能力、限制与成功标准 |
| 使用 | [Handbook](handbook/README.md) | 现在怎样完成旅程，怎样判断完成与恢复 |
| 实现 | [Design](design/README.md) | 模块、接口、数据与运行机制 |

产品能力到旅程、实现的映射见 [Product 当前系统说明](product/P-0001-current-system.md)；
同步更新规则见 [四层文档维护合同](design/80-verification/documentation.md)。
ADR 是决策历史，Research、Brief 与 Handoff 不是当前状态的依据；待完成事项归 Work。

## 补充操作参考

下面的索引按顶层文档的当前 frontmatter 生成，不替代上面的四层系统说明。

<!-- DOC-INDEX:START (auto, gen-design-index.py) -->
### Runbook(会再执行的操作程序)

| 文件 | 摘要 |
|---|---|
| [`codex-onboarding-runbook.md`](codex-onboarding-runbook.md) | 每个 OS account 一次 curl bootstrap；之后 Codex 内通过 OC App MCP Prompt 使用 OC，Client、credential、Project Binding 与 Runner 均由 Agent 管理。 |
| [`core-to-beijing-connectivity-runbook.md`](core-to-beijing-connectivity-runbook.md) | 新加坡核心机 → 北京暴露机 连通 runbook(避坑 + 持久化) |
| [`core-zone-firewall-baseline.local.md`](core-zone-firewall-baseline.local.md) | 核心私域各机器的云防火墙与 tailnet ACL 操作基线。 |
| [`dify-deploy-runbook.md`](dify-deploy-runbook.md) | 北京 Dify 部署 runbook(公网产品实例 · 2c/4G · pgvector) |
| [`l3-dmz-proxy-deployment-runbook.md`](l3-dmz-proxy-deployment-runbook.md) | L3 承载机上部署 DMZ 消毒代理 + 网络单向隔离(创始人执行:需 root/网络权限) |
| [`l3-host-tailnet-onboarding-runbook.md`](l3-host-tailnet-onboarding-runbook.md) | 接入 tailnet runbook(核心私域 · tailnet-only) |
| [`partner-handbook.md`](partner-handbook.md) | Partner 用自己的 OS 与模型账号，通过一次 OC Client bootstrap 接入唯一 OC App；以后只在 Agent 内使用 OC 命令。 |
| [`remote-access.md`](remote-access.md) | 哪些面允许暴露、按 ADR 0082 穿透分级怎么暴露 |
| [`upgrading.md`](upgrading.md) | 跟进社区最新版(改钉子,不是自动) |
| [`windows-vps-build-runbook.md`](windows-vps-build-runbook.md) | 让大脑/CC 从 4 层控制这台机(传输=Tailscale B) |

### Reference(活参考:心智模型 / 机制考证)

| 文件 | 摘要 |
|---|---|
| [`cc-codex-collab-standard.md`](cc-codex-collab-standard.md) | CC(Ubuntu)设计 ↔ Codex(Windows)执行,git 当总线、文档当契约 |
| [`team-references.md`](team-references.md) | Team / Reference 精选清单(权威 + 活跃,2026-06-08 调研) |
<!-- DOC-INDEX:END -->
