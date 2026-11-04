---
doc: evidence
title: "ContextOctopus private deployment lifecycle foundation"
status: draft
last_reconciled: "2026-10-29"
---

# ContextOctopus 私有部署交付证据

## 结论

三条入口已经共享同一套可执行 lifecycle foundation，但 **Personal release 仍为 blocked，不能宣称普通用户已可
一键安装**。已完成的不是三套部署脚本，而是一份 placement-neutral 合同：签名 release 获取、只读 doctor、
安装、首次 Owner、状态与诊断、证据化更新、自动/手动同格式回退、备份 gate、隔离恢复，以及 ready 后交给
Distribution 连接 Agent。

产品边界保持如下：

- Deployment 只拥有一套私有服务端实例和它的生命周期；
- Distribution 只在实例 ready 后连接 Agent/Hand；
- Ops/Recovery 是受信任的仓库内部执行引擎，不成为普通用户需要理解的新产品层；
- placement 与付费正交，基础安装、更新、备份、恢复、诊断不做许可证裁剪；
- 官网账号保持可选，私有 Account authority 与工作数据不依赖官网在线。

## 实现证据

| 能力 | 代码证据 | 当前判定 |
| --- | --- | --- |
| 三路径同 profile | `deployment/model.py`、`deployment/doctor.py` | local / recommended-cloud / existing-server 只改变 placement 检查和 edge |
| 在线/离线 release | `deployment/acquire.py`、`deployment/signature.py` | 受限 staging、拒绝 traversal/link/device/extra、固定 CI Sigstore identity |
| 安装 | `deployment/executor.py`、`deployment/compose.py`、`deployment/instance.py` | dry-first、显式 apply、单 edge、digest image、owned bind、无 build/shell/prune；双 release 指针半切换可补偿 |
| 宿主边界 | `deployment/release.py`、`deployment/docker_environment.py` | probe 只达 loopback 8787；Compose 禁外部 file input；忽略 ambient remote Docker routing；Personal release 禁 resident Hermes |
| 首次 Owner | `deployment/owner.py`、`oc_app/modules/account/adapters/users.py` | 复用空库、15 分钟、单次、hash-only Account 协议；Deployment 不落 secret |
| 更新与自动回退 | `deployment/update.py` | 备份证据绑定当前 release；同格式失败探测旧版；迁移后失败要求 restore |
| 手动回滚 | `deployment/rollback.py` | 只允许 previous 同 data format；上一版本探针通过后才换指针；不恢复数据 |
| 备份 | `deployment/backup.py`、`deployment/recovery.py` | 计划/证据合同已实现；真实 writer drain adapter 缺失时 apply fail-closed |
| 恢复 | `deployment/restore.py` | 固定 owner argv、全新隔离目录；无 live overwrite/start/cutover 假承诺 |
| 故障诊断 | `deployment/status.py`、`deployment/diagnostics.py` | 只含 allow-list 状态/收据摘要；不读日志正文、配置值或自动上传 |
| Agent 接入 | `deployment/handoff.py` | 只传 ready endpoint 与 `oc connect` argv；credential/device flow 仍归 Distribution |
| 云入口 | `deployment/providers/digitalocean.py` | 用户直接付云商、不交云 token；cloud-init 只准备已验签 release，不冒充 install/first-run；入口保持 blocked |
| 已有服务器 | `deployment/ingress.py` | 只生成 review-only edge 片段；不改 Nginx/Caddy、防火墙或其他 workload |

所有 placement 只允许一个用户可达的产品入口。local / existing-server 的 release 必须精确发布 loopback
`8787`；recommended-cloud 必须发布受管 `443`，并保留 release ready probe 使用的 loopback `8787`，但不能
再发布其他公网或 loopback 端口。`8932` 是实例网络内部 OC App/MCP 端口，不能成为主机入口。

## 本地验证记录

| 命令 | 结果 |
| --- | --- |
| `uvx ruff check deployment` | PASS |
| `python3 -B deployment/tests/selftest_deployment.py` | PASS |
| `uvx --with jsonschema pyright deployment` | PASS，0 errors / warnings |
| live CLI matrix：三种 `plan` / `doctor`、`cloud-plan`、空实例 `status` / `diagnostics` | PASS；三种 placement 均为同一 Personal profile，未发布 release、宿主资源和端口问题分别 fail-closed；云入口保持 blocked |
| local Docker Compose dotenv round-trip | PASS；`$`、单/双引号、末尾反斜杠进入临时容器后与规范配置逐字一致 |
| `PYTHONPATH=. uv run python -B oc_app/tests/check_account_recovery.py` | PASS；bootstrap/reset hash-only lifecycle |
| `npm test` in `cockpit/panel` | PASS，42/42 |
| targeted Playwright `ui-contract/handbook-admission.spec.ts` | PASS，Chromium 4/4，包含 `/app#bootstrap` fragment 清除与首次 Owner |
| Distribution managed-unit lifecycle | PASS |
| Distribution uninstall | PASS |
| Distribution Client MCP bridge | PASS |
| `ops/tests/selftest_recovery.py` | PASS，37/37 |
| `ops/tests/selftest_final_recovery_review.py` | PASS，10/10 |
| temp-copy `gen-design-index.py` + `cmp` | PASS，41 篇设计索引无差异 |
| `git diff --check` | PASS（任务文件） |

未把测试夹具的成功说成真实主机验收。尚未执行干净 Docker Desktop、DigitalOcean Marketplace、已有负载服务器
或灾难主机的端到端演练，也未发布 OCI image / SBOM / provenance / Sigstore bundle。

## 明确阻断与失败证据

`deployment/personal-runtime.json` 是 release gate。当前阻断包括：repo-less OC App image、高级 provider 解耦、
同实例 Cockpit、空 owned-storage 初始化/激活、单 edge release、Kanboard digest、writer maintenance、恢复业务
探针与 release CI。推荐云还单独需要签名 installer acquisition interface 与 first-login wrapper；当前 provider
adapter 不再输出实际 CLI 不支持的 `install --release-url --non-interactive-first-boot` 伪链路。

Hermes 不在 Deployment 的 deferred optional 清单中。release loader 会拒绝 Hermes service/image；Hermes 若继续
使用，只能作为 Distribution 连接的外部 Agent/Hand，不能成为 Personal 安装、更新、备份或恢复的依赖。

Account HTTP 全进程测试未通过启动阶段：当前 vendored Contexture 不导出 OC App 需要的
`ExplicitSchemaTool`。这验证了 immutable image 必须锁定一组真正相容的 Contexture/OC App 版本；本任务没有
通过修改或跳过测试来隐藏它。Account 领域测试、Panel 42 项和真实浏览器 bootstrap UI contract 仍分别通过，
因此证据只支持“协议/界面已存在，完整 Personal runtime 依赖仍 blocked”。

文档 validator 当前有 5 个与本任务无关的既有问题：`portfolio.md` 的 Role 词表链接，以及四份旧
`docs/work/contextoctopus-*` 缺 frontmatter；另有 2 个旧 research TODO warning。本任务产生的 design 术语错误
已修正并复验，没有顺手改写这些无关历史文件。

无选择器的仓库级 `uv run pytest -q` 不是当前有效 gate：它会递归收集 vendored Contexture/Hermes/Omnigent
及 live provider 测试，在测试执行前因未安装各 vendor 的独立 optional dependencies 和 package roots 产生 61 个
collection errors。没有据此修改 vendor、安装无关依赖或跳过测试；本交付使用上表中各 owner 自己的可执行 gate。

## 发布判定

- **可以 review / 继续实现**：是。
- **可以用签名 fixture 验证 lifecycle**：是。
- **可以把 operator core stack 当 Personal release**：否。
- **可以公开“普通用户一键部署”按钮**：否。
- **下一解除门顺序**：repo-less OC App + compatible Contexture → optional provider unavailable adapters →
  same-instance Cockpit/one edge → fresh storage/Owner bootstrap → digest-pinned Kanboard → writer drain →
  multi-arch release CI → 三路径真实演练。Restore probes/cutover 已在后续非空真实容器证据中关闭。
