---
id: "0150"
title: "一个原生运行时、两种部署形态；Work Task 权威进入 OC Object DB"
status: accepted
date: 2026-11-09
decision: "OC 的私有中心只有一种交付物：内置 CPython 的原生运行时，由 supervisor 管理 oc-app、omnigent-server、prefect-server、work-automation 四个本机回环进程，全部使用 SQLite。它有且只有两种部署形态：本地（只允许本机应用和 Agent 访问）与私有云（用户自己的服务器，由内置 HTTPS 入口对外提供访问，地址由用户选择公网 IP 或自己的域名）。Docker Compose 发布链、Nginx edge、两个 PostgreSQL 和 Kanboard 全部退役；Project Task、生命周期与依赖 DAG 的权威改为 OC Object DB 中的 Work 数据集。官方只负责账户、会员和安装包/更新，不保存也不转发用户的业务数据与流量。"
why: "目标用户是会用 Agent 但不一定会编程的普通人，要求先安装 Docker/WSL、配置域名与证书使产品实际不可用；本地与服务器使用两套交付物又会让同一产品出现两种行为。原生运行时让本地与服务器完全一致，备份可以互相恢复。Kanboard 是唯一的非 Python 依赖，而 OC 只使用它的十个存储操作，由 Object DB 承担后不再有外部 Task 权威。官方不进入用户的数据与网络路径是产品承诺，因此不采用官方中继或官方分配域名。"
design_refs: [topology, delivery, modules, data, operations]
deciders: [founder, architect]
tags: [delivery, runtime, work, deployment, personal]
depends_on: ["0126"]
related_to: ["0111", "0125"]
supersedes: null
superseded_by: null
---

> 2026-11-10 按 [ADR 0154](0154-agents-pull-work-under-a-lease-and-omnigent-exits.md) 修订：原生运行时只运行 `oc-app`，私有云再加 `edge`；`omnigent-server`、`prefect-server` 与 `work-automation` 已删除，只占 443。

# 0150. 一个原生运行时、两种部署形态；Work Task 权威进入 OC Object DB

## 决策

```text
本地：    桌面应用 ── supervisor ── oc-app / omnigent / prefect / worker     只监听 127.0.0.1
私有云：  systemd  ── supervisor ── 同上 + https-edge(Caddy 443/8443)         公网 IP 或自有域名
```

- 运行时代码在 `deployment/native`；安装包由 `deployment/native/build_bundle.py` 构建，依赖以哈希锁定。
- 私有云的证书由内置入口直接向证书机构申请和续期；IP 地址使用短周期证书，域名使用默认自动 HTTPS。
- 两种形态的数据格式相同，`backup`/`restore` 可以在两者之间搬迁；访问地址可用 `contextoctopus address` 切换。
- Work 的存储端口 `WorkStore` 只有一个实现 `ObjectDbWorkStore`（数据集 `sql.work-tasks`）。
  Task 引用格式 `kanban://<project>/_work/<id>` 是已持久化的身份，保持不变。
- ADR 0126 的主链「Task → Omnigent Hand → Prefect Attempt」不变，只是 Task 权威从 Kanboard 变为 OC Work。

## 后果

- `deployment/` 的容器安装、更新、回滚、快照、恢复、OCI 发布与 Marketplace 镜像全部删除，不保留兼容路径。
- 本地形态不提供任何远程访问途径；需要手机、多设备或云端 Agent 的用户使用私有云形态。
- 发布物从镜像变为签名的运行时归档（`deployment/native/release.py`、`deployment/release_host.py`）。

设计与交接：`docs/briefs/oc-commercial-end-state-design.md`、`docs/briefs/local-native-runtime-handoff.md`。
