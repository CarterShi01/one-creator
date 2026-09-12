---
doc: research
title: "Repository redundancy audit outside oc_app"
last_reconciled: "2026-09-12"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# Repository redundancy audit outside `oc_app`

> ⚠️ 历史调研档：这是 2026-09-12 的代码与可达运行态证据快照，不是持续更新的架构真相。
> 活事项已收割到项目级开放事项台账，后续删除必须重新核实当前运行态。

## 1. 范围与结论

本轮按 `docs/TODO.md` 的顺序盘点，但按 Founder 指令明确排除 `oc_app/**`：

1. `cockpit/web`、`cockpit/web-next` 与发布/路由/回滚链；
2. 已跟踪的生成物和 lockfile；
3. `ops/**`；
4. `distribution/**`；
5. `tools/**`。

未读取或改动未跟踪的 `.claude/**`、`team/**`，未读取 `.env`、凭据或 Provider 私有状态；
`vendor/**`、开源组件原始实现和历史 ADR/evidence/handoff 不作为删除候选。

基线为 `b94b2a9db`。受控规模：

| 范围 | tracked | 文本文件 | 二进制 | 文本行 |
| --- | ---: | ---: | ---: | ---: |
| `cockpit/web` | 164 | 164 | 0 | 33,369 |
| `cockpit/web-next` | 234 | 221 | 13 | 22,456 |
| `ops` | 36 | 36 | 0 | 7,256 |
| `distribution` | 76 | 69 | 7 | 8,357 |
| `tools` | 49 | 49 | 0 | 7,109 |

**结论：没有证据支持删除整个 Legacy Web、任一 lockfile、Ops/Distribution 生成投影或发布包。**
已安全收敛的只有可证明不改变线上行为的治理漂移、无效平台锁定项和断裂工具引用。所有涉及
外部宿主安装副本、回滚路径或一次性迁移完成状态的候选继续保留。

## 2. 已完成的安全收敛

### 2.1 Cockpit 双产品真相

提交 `5f2aeed76` 完成：

- 将“`web-next` 已接替 `web`”纠正为 ADR 0132 的双产品事实；
- `oc-next` 是 Cockpit Next 独立入口，`oc` 继续运行 Legacy Cockpit；
- Surface 功能迁移完成不构成 Legacy 退役授权；
- 修正 migration README、decision、startup catalog、Cockpit README 和当前设计/E2E 文档；
- Legacy 源码、发布链、UI contract 和 dormant cutover/rollback 资产均未删除。

验证：Cockpit migration control plane 为 28 Surfaces、61 actions、54 route fixtures；Startup Catalog
33 项通过。

### 2.2 lockfile 与生成来源

提交 `b94b2a9db` 完成：

- `uv.lock` 对齐项目 `requires-python >=3.12`，删除只服务 Python 3.11 的 wheel、条件依赖和旧
  resolution marker，共净减 352 行；没有删除任何仍受支持解释器所需包；
- `uv lock --check`、`uv sync --frozen` 和 Distribution bootstrap selftest 通过；
- 修正 `docs/generated/infra-system-view.md` 的生成器来源，并让生成器以后能检查旧来源漂移；
- 修复 `capture_mcp_wire.py` 对已删除 `e2e/lib` 的 import，改为复用现役
  `deployment_contract/mcp_call.py`。

### 2.3 Distribution 发布资产

六组 Hand runtime/architecture tar 和 manifest 已用当前能力 manifest 与编译器确定性重建；
`build_release.py --check` 现在会在临时目录重建并逐字节比较，runtime 与 architecture 两个 profile
都接入统一离线 gate。缺失产物反例会失败，runtime bootstrap 与三目标 architecture 安装/卸载自测通过。

### 2.4 Ops deprecated copy 防漂移

Startup Catalog 自测现在要求每个登记路径都受 Git 跟踪；`deprecated-copy` 只能来自两个已知 tunnel
兼容副本，必须指向 catalog 中的 Hands owner unit，并在忽略注释和无语义的 directive 顺序后保持等价。
这不是退役完成证明，但能在外部宿主核验前阻止兼容副本新增或悄悄分叉。

## 3. Cockpit inventory

| 路径/组 | 分类 | 生产/测试证据 | 处理 |
| --- | --- | --- | --- |
| `cockpit/web/**` | 保留 | ADR 0132 保留 Legacy 产品；`cockpit/deploy-web.sh`、Compose `web`、CI 和 UI contract 仍直接使用 | 不删 |
| `cockpit/web-next/**` | 保留 | 独立 `oc-next` 产品、唯一 Persona System E2E、独立不可变 release | 不删 |
| `cockpit/frontend-core/**`、`cockpit/contract/**` | 保留 | Next 和 Panel 的构建/合同输入 | 不删 |
| `cockpit/deploy-web.sh`、`cockpit/release-remote.sh`、`tools/release-cockpit.sh` | 保留 | 当前 Legacy + Gateway/Panel 发布链 | 不删、不合并 |
| `cockpit/deploy-web-next.sh`、`tools/release-cockpit-next.sh` | 保留 | 当前 Next 独立发布链 | 不删、不合并 |
| `cockpit/operations/*cutover*`、`*legacy*` | 保留 | ADR 0132 要求 dormant、Founder-gated，仍是审计/回退集合 | 不拆散 |
| `cockpit/web/ui-contract/**` | 保留/待迁移 | 在线 Legacy 产品回归面；部分仍被 CI 和 Provider Journey 使用 | 退役决策前不删 |
| `tools/publish-cockpit.sh` | 待外部验证 | 默认硬停用，仓内无现役 caller；但历史兼容 remote 可能仍用于归档恢复 | 北京机与远端引用核清后再删 |
| `tools/oc-cockpit-release.beijing-root.sh` | 待外部验证 | 已被 deploy 用户的 `release-remote.sh` 替代；曾安装到 `/usr/local/sbin` | systemd/cron/sudoers/安装副本核清后再删 |

当前工作站和 WSL 无法解析 `beijing-idea-factory`，故没有把“仓内无调用”误当成“外部无调用”。

## 4. 生成物与 lockfile inventory

### 4.1 保留的 lockfile

- 根 `uv.lock`：Python 可复现环境，CI 使用 `uv sync --frozen`；已清除不再受支持的 Python 3.11 分支。
- `cockpit/{gateway,panel,web,web-next}/package-lock.json`：四个独立 package/Docker build 输入，不是重复锁。
- `experiments/*/package-lock.json`：对应两个不同且仍可构建的实验；退役整个实验前不能只删 lock。
- Hermes、Omnigent、Happy 的 `source.lock.yaml`：锁定不同上游和构建目标，由 source manager 与运行布局门消费。

### 4.2 保留的生成/发布资产

- `.gen/oc-app-capability-manifest.v2.json`：Distribution package 编译入口且有 freshness gate；
- `.gen/omnigent/agents/**`：Provider 自足导入包，启动前执行 `--check`；
- `ops/compose/stack.yml` 与 `.gen/ops/core/*.json`：根 Compose、Operations 观察和部署直接消费；
- `distribution/.gen/releases/**`：`ReleaseCatalog`、本地 CLI 和离线安装直接消费；
- `cockpit/panel/resources/role-map/current.v1.json`：Panel 运行输入；
- 自动生成的 ADR/Design/Work/Docs 索引与 Infra 视图：CI 采用“提交投影 + drift gate”策略；
- E2E manifests、wire baseline、Cockpit release evidence：测试控制面或不可变发布证据。

### 4.3 发布漂移已收敛

隔离重建曾发现六组 Hand runtime/architecture tar 和 manifest 落后于当前编译输入；差异集中在
`package.json` digest 与 Claude/Codex plugin version，能力 manifest 本身一直通过 freshness check。
本轮按完整 release pair 重建而没有删除这些安装输入，并把 runtime/architecture freshness 比较接入
统一离线 gate，避免以后逻辑自测全绿但 `ReleaseCatalog` 仍提供旧包。

## 5. Ops inventory

| 路径/组 | 分类 | 理由/下一步 |
| --- | --- | --- |
| environment、runtime generator、generated stack、deploy entry、source manager | 保留 | 根 Compose、core apply、source lock 和 CI 直接消费 |
| host cron / notebook provision | 保留 | 现役宿主幂等编排与权限测试 |
| observe / doctor | 保留 | 当前健康面和 FounderSignal 来源 |
| recovery 全组 | 保留 | 当前 GPG/Git/SSH/restore 实现，Storage 全量验收直接调用 |
| 两个 `ops/deploy/omnigent-*-reverse-tunnel.service` | 待外部验证 | catalog 已标 `deprecated-copy`，owner 文件在 Hands；先核三类宿主安装来源 |
| `ops/migrations/infra-to-ops-host-paths.sh` | 待外部验证 | 统一 cron reconciler 已能清旧路径，但无所有受管宿主完成 receipt |

两个 tunnel compat copy 与 Hands owner copy 目前语义等价，但外部 systemd 的 `FragmentPath`、安装脚本和
运维 checkout 未核清前不删。

## 6. Distribution inventory

以下均保留：

- resolve → plan → render → package → apply/rollback/uninstall；
- repo-less Client substrate、project binding/adoption、managed unit、credential lifecycle；
- target descriptors、Release facade 和全部 14 个已提交 release 文件；
- Claude Code v1 migration 与 Client state migration：仍在安装/bootstrap 路径中执行且有 rollback 测试。

不能因静态 import 少而删除 Client 文件：它们被打入 repo-less bundle 后动态调用。不能因 tar 可重建而删除：
当前服务和 CLI 直接从提交目录读取。

## 7. Tools inventory

| 路径/组 | 分类 | 处理 |
| --- | --- | --- |
| architecture/contract/generator/infra/project validators | 保留 | CI、统一 gate 或生成 freshness 直接消费 |
| verification gates 与 deployment contract | 保留 | 覆盖层次不同，不是同名重复 |
| comment 工具组 | 保留 | 增量门、存量审计、提取和语义不变检查职责不同 |
| `capture_mcp_wire.py` | 已修复 | 保留完整 Tool schema/resource template 快照能力，复用现役 MCP client |
| `provider_journeys/**` | 待迁移 | J03/J04/J05 尚未逐断言吸收，真实 Provider/terminal 证据不可由 UI 成功替代 |
| `audit_workflow_seams.py` | 待迁移 | 五个 race/recovery 断言尚未全部进入常驻测试 |
| `tools/migration/reconcile_account_admission.py` | 待外部验证 | 无 fleet-level migration completion receipt |
| `tools/project/generate_declaration_view.py` | 待裁决 | generator/consumer 要求产物存在，但 hygiene 将同一路径标为 retired；排除 `oc_app` 时不得单边删除任一方 |
| `release-cockpit*.sh` | 保留/待迁位 | 两条独立产品发布行为仍有效；只能迁 owner，不能合并或删行为 |

## 8. 删除门与下一轮动作

只有同时满足以下条件才从“待验证”转为“删除”：

1. 仓内 import、shell、CI、Compose、startup catalog、runbook 与恢复引用清零或完成迁移；
2. 外部宿主的 systemd/cron/sudoers/安装副本与 checkout 来源已核实；
3. 替代实现具有相同权限、幂等、失败和回滚语义；
4. 定向测试、全量门与真实发布/恢复演练通过；
5. 删除独立成 commit，可执行回退。

当前继续动作：

1. 在可解析 `beijing-idea-factory` 的核心机只读核旧 Cockpit wrapper；
2. 在核心、北京、Singapore/public-edge 核 tunnel unit `FragmentPath` 和安装来源；
3. 取得 host-path 与 Account admission 的 fleet completion receipt；
4. 先迁移 Provider Journey/workflow seam 断言，再删除迁移期测试；
5. `oc_app/**` 留待另一个明确授权的审计轮次。
