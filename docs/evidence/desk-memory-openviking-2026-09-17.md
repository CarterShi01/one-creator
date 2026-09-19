---
doc: evidence
title: "Desk/Memory OpenViking：本期实现、验证与生产门"
status: implementation
last_reconciled: "2026-09-17"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# Desk/Memory OpenViking 本期证据

## 1. 结论与证据口径

**default local / optional ready-controlled；本期核心实现与定向验收已完成，生产未切换。**
代码完成不等于 full 验收完成，更不等于生产已上。默认 `local` 未选 OV 时不运行 provider；
选择 `openviking` 后缺配置、未激活或不可达均失败关闭，不 fallback、不双写旧 local 正文。

本页依据 2026-09-17 分层测试与主代理最终终端结果整理，未部署或迁移生产；
不读取密钥、dotenv、Notebook 或 provider 私有数据，不改已有 research/旧 EOF。
数值按独立测试组、scenario、unittest 和历史记录分别列示，不拼成一轮 full PASS。
最终后端结果已确认，随后仅增加 Panel 两条安全正则的 lint 说明并重跑 Panel/lint；
工作区仍有并行修改，本文不是冻结整个工作区后的完整测试收据。

参见[详细设计](../briefs/desk-memory-openviking-detailed-design.md)、
[执行计划](../briefs/desk-memory-openviking-execution-plan.md)与
[provider 运维说明](../../storage/providers/openviking/README.md)。早期 15/46 等数字仅为切片历史，
最终分层验收以本页及 provider README 的最终补充为准。

## 2. Source / authority 范围

| 来源 | OV root 下映射 | owner 与排除边界 |
| --- | --- | --- |
| `desk.files` | `content/desk/<relative>` | founder 私有 Desk；包括 Project 选择 Desk 的文档目标 |
| `memory.global` | `content/memory/global/<relative>` | Memory 既有 global 授权，不改成全私有/全共享新语义 |
| `project.memory` | `content/memory/projects/<project>/<relative>` | 项目授权与长期正文；不借此开放 tasks 子树 |
| `memory.task-context` | `content/memory/projects/<project>/tasks/<task>/context/<relative>` | Memory 正文，Work 仍管 Task 生命周期、managed/archive |

Project 六文种 policy、Knowledge Promotion、业务 ref 与实际 actor 保持原合同。
**排除** Notebook/Vault、Goal、Project Git/ProjectWorkspace、未批准的 notes/resources/docs、
Hermes native Home、OC SQL；迁移不枚举这些正文，不复制第二真源，也不读取 provider 内部文件。
源 plan metadata 上限 10000；未知隐藏项、非空 trash、链接/特殊文件、冲突与超限明确 blocked，
不静默跳过。源只读保留，不默认删除；fresh/copy 二选一，copy create-only、逐文件公开读回核验。

### 实现锚点（范围索引，不是本次修改清单）

- Desk rename：[module](../../oc_app/modules/desk)、[capability](../../oc_app/capabilities/desk)；
  只退役 Desk-owned Workspace，ProjectWorkspace/执行 cwd 不改。旧源删除阻塞已用
  forward-slash patch 解决，Desk/domain layout 已通过，不再列为 pending。
- Storage：[公共 API](../../storage/api.py)、[provider](../../storage/providers/openviking)、
  [client](../../storage/providers/openviking/client.py)、[store](../../storage/providers/openviking/store.py)。
- 业务接线：[Desk adapter](../../oc_app/modules/desk/adapters/openviking.py)、
  [Memory/Task adapter](../../oc_app/modules/memory/adapters/openviking.py)、
  [Project context](../../oc_app/modules/project/context_storage.py)、[bootstrap](../../oc_app/bootstrap/service.py)。
- 可选运维：[operations](../../storage/providers/openviking/operations.py)、
  [runtime](../../storage/providers/openviking/runtime.yaml)、[compose](../../storage/providers/openviking/compose.yaml)、
  [core](../../ops/environments/core.yaml)、[startup catalog](../../ops/startup-catalog.yaml)。
- 搜索：[业务测试](../../oc_app/tests/check_content_search.py)、[真实 HTTP 测试](../../oc_app/tests/check_openviking_live_http.py)、
  [UI 契约](../../cockpit/web-next/ui-contract/content-search.spec.ts)。

## 3. 已实现的并发、身份与搜索合同

- 单机所有 OC writer 共用一套 endpoint/root/key binding 和同一物理 coordination/稳定锁；
  锁内读原始 bytes/hash、比 etag、保存后公开读回。不宣称 OV 原生 CAS 或分布式事务，
  不支持 provider UI/MCP 直接写、多主机 writer 或第二 coordination 绕过锁；没有新 DB queue。
- post-retry fix 已补：仅 batch write 可对确认在写前发生的 `path_busy` 有限重试。
  核验路由/单 write、409/CONFLICT、retryable boolean 与 resource，在同锁/同 payload 下受次数与
  累计 deadline 限制。普通 busy/409、写后验证 busy、断连、超时或可能部分提交都不构成安全重放证据。
  未知 pending 阻断后续全部协作 writer；不能因先前一次 busy 就忽略后续 unknown。
- `credential_sha256` 将 endpoint/root/key 绑定于本地 binding/pending，不存明文 token；
  这不是远端 tenant/account/user 认证 proof，也不证明远端 ACL、写权限或正确内容。
  key 轮换没有自动 rebind，不能手改 binding 或新建 coordination 绕过未决操作。
- reconcile 默认只读；acknowledge 需要精确 pending/identity/receipt/expected outcome，
  加 operator evidence 确认所有 writer 停止、旧请求终止、provider 重启，并在同锁内核对原
  known-after。known-before、任意替代内容、不完整树或 I/O 错误均拒绝，**不是 blind-clear**。
  operator attestation 不是机器可验证的终止证明，清 pending 不自动完成 owner 的多步骤操作。
- MCP `desk/search`、`memory/search` 与对应 HTTP GET 已接线；Cockpit 语义按钮显式提交。
  查询限定获准 target 子树，只接受 L2 资源命中，不返回共同父目录摘要/回收/内部收据；
  后续正文仍从原 owner 读取。local 返回能力不可用，不拿文件名过滤冒充 semantic。
- plan 默认无网络/初始化；首次 initialize 即写 active binding，应用仍 local，不能把
  active 误作 copy/verify 完成。verify 证明固定源集合匹配，不证明远端无额外内容、ACL 或恢复完整。
  Ops feature 启用、binding active、源校验、应用切换是不同状态。

## 4. 验证记录（独立测试组，最终结果已核对）

固定原版 **OpenViking v0.4.20**，digest：
`sha256:b9827753d035f4157b5b318865907fd18f738924ad6398c86feb1182f209825b`。
真实容器只说明服务不是 fake HTTP；下游 embedding/VLM 仍为隔离 loopback 协议夹具。

| 分层 | 结果 | 口径与覆盖 |
| --- | --- | --- |
| P2 raw 真实原版（prior） | 1 PASS，约 16 秒 | 早期 raw bytes/API 证据，不冒充修复后最终重跑 |
| P3 真实 content + live HTTP search | 2 unittest PASS，105.858 秒 | content 13 + HTTP search 5 = 18 scenarios，不是 18 unittest |
| P4 真实 copy | 1 PASS，15.749 秒 | fresh/copy、四源、同 hash 续传、独立 verify；不是生产 Compose 验收 |
| P2/P4 final fake | 77 PASS | 48 provider + 29 operations |
| P3 fake business | 16 PASS | Desk/Memory/Task/Project/owner 回归 |
| search | 7 PASS | scoped search 与权限/输入/返回边界 |
| 上述三个独立 fake/业务/search 组 | **100 PASS** | 77 + 16 + 7，不叠加 live scenario 或历史 15/46 |
| Desk / domain layout | PASS | P1 删除残留问题已解决 |
| role map / Ops generator `--check` | PASS | 293 tools / 150 HTTP routes / 20 facts / 18 edges |
| 完整后端 architecture | PASS | 20 migrated modules / 8 dependency edges / 0 ledger-owned legacy paths |
| Panel build + tests | PASS / 8 PASS | 搜索 3 + Task 5；最终注释修改后再次通过 |
| Playwright 新增 UI 契约 | 3 PASS，12.6 秒 | Desk、Memory、Task/Project 原 owner 读取 |
| 限定前端 lint | PASS，exit 0 | 11 个搜索相关文件，项目配置，`--max-warnings 0`；不是全仓 lint |
| 前端 architecture / CSS tokens | PASS | 不替代完整前端构建 |

真实 P3 交接覆盖 raw root、ACL bounds、8 MiB 文件/64 MiB 目录边界、Task、Project、source
及 HTTP search；不由这些隔离测试推断生产租户 ACL 或真实模型检索质量。
入口：[P2 raw](../../storage/providers/openviking/test_live.py)、
[P3 content](../../oc_app/tests/check_openviking_live.py)、
[P3 HTTP](../../oc_app/tests/check_openviking_live_http.py)、
[P4 copy](../../storage/providers/openviking/test_operations_live.py)、
[provider contracts](../../storage/providers/openviking/test_openviking.py)、
[operations](../../storage/providers/openviking/test_operations.py)、
[business](../../oc_app/tests/check_openviking_content.py)。

另有切片历史 Compose `config --quiet`、34-store schema 通过；startup catalog 使用临时 Git
索引纳入新 compose 后 33 项通过，未改真实索引；不将其合并为生产环境验收。
generator 已由主代理运行并检查；最终回归确认见下节。

## 5. 最终回归确认与工程阻塞

- post-retry/binding/reconcile 修复后的最后后端终端结果已确认：77 tests / 55.742 秒、
  16 tests / 29.487 秒、7 tests / 3.967 秒均 PASS；最后完整 architecture 亦 PASS。
  对应入口为 provider + operations unittest、`check_openviking_content`、`check_content_search`
  与 `check_oc_app_architecture`；此前暂时 ImportError/fixture/缩进失败均被后续成功运行覆盖。
- 前端 full build：并行既有 `SystemTopBar` props 缺 `handbookHref` / `handbookTitle`，
  **PREEXISTING、非本任务**；不覆盖并行修改，仍不报完整前端构建通过。
- lint 环境阻塞已绕过：从临时目录用 npm 缓存显式取得 Node 22.14.0、oxlint 1.71.0 与同版
  Windows native binding；项目原依赖与锁文件不变。沿用项目配置检查 11 个搜索相关文件，
  `--max-warnings 0` exit 0。两个有意拒绝控制字符的正则增加局部 lint 说明，未改变安全行为。
- 架构输出 20 与 domain layout 19 的差异为旧 workspace 的空目录/pycache；只读检查旧 module
  与 capability 树无非 pyc 文件。旧源删除已完成，不改检查器或清理其它工作区文件。
- P5 定向验收和 P6 交付记录已收口，但完整前端构建及生产门仍未通过；未 commit/push，
  未冻结包含并行修改的整个源码树，不能声称全仓所有测试已通过。

## 6. 生产阻塞（外部批准与环境门）

1. 实际部署 host/env 与 clean、origin/master、required paths/files、容量门；不是仅准备源码。
2. 已确认的私域 literal endpoint、OC 容器到 host 的真实可达性、防火墙与受限服务凭据；
   loopback/host-network 测试不证明实际 Compose bridge、UID/GID/卷权限或生产挂载正确。
3. 批准的 embedding 与可选 VLM model/key、真实维度、出网/额度/费用；不从现有密钥猜测或复用。
4. 真实停写清单、源 plan/blocked 处理、copy/fresh 与公开读回 verify、目标 root/ACL 独立核验；
   endpoint/root/key/coordination 统一且无 pending 后，才显式切换应用并验业务路由。
5. 独立加密备份、同版隔离恢复、身份/ACL/索引核验与回滚窗口。**全自动 OVPack restore 尚未完成**，
   人工操作说明、source verify 或 `/ready` 200 均不算完整生产恢复证明。

## 7. 已知限制（不是隐含的已完成功能）

| 边界 | 当前实际能力 / 尚未完成 |
| --- | --- |
| 附件容量 | 原 Desk 默认 1 GiB；当前 OV 单文件 8 MiB，未验证另通道支持更大附件，明确拒绝而非静默截断 |
| 网络 byte budget | 完整下载单文件（不超过 8 MiB）后截取返回；不是 range/stream 网络流量预算 |
| 目录核验 | move/对账 manifest 最多 4096 nodes / 64 MiB，包含 owner 内部收据；不是全库总容量 |
| 迁移清单 | plan metadata 最多 10000；与文件/目录传输上限不同，超限失败不是分页完成 |
| 并发 | 同机共享稳定锁的协作 writer；无原生 CAS、多主机协调或外部直写支持 |
| 认证绑定 | token hash 只是 endpoint/root/key identity binding；不是远端 tenant 认证/ACL proof |
| 搜索 | scoped L2 资源，不返回共同父目录摘要；fake semantic 模型不证明相关性/质量/费用 |
| unknown | 只能以可信 operator evidence + 原 known-after 受控确认；没有盲清、任意接受或自动 repair |
| 恢复 | OVPack 非原子快照，不含全部 auth/运行状态；全自动 restore not done，不能冒充精确回滚 |
| local | 未选 OV 时的默认模式，不是选择 OV 后故障时的自动 fallback |

本页不改历史 storage source count/旧 production-blocked 结论；正式现状入口：
[知识系统](../design/20-modules/knowledge.md)、[Storage](../design/60-data/storage.md)、
[集成](../design/40-runtime/integrations.md)、[Storage README](../../storage/README.md)。

## 8. 本次文档收口检查

- 限定 8 份 Markdown；provider README 逐行去掉前导空白后与编辑前完全一致，format-only PASS。
- 8 份文档共 93 个本地链接目标存在性检查 PASS；未访问链接目标的密钥/Notebook 正文。
- 指定路径的 Git `diff --check` PASS；不运行源码/业务测试或架构 generator。
- Markdown 检查使用 WSL 已有 Node 20 与兼容 `markdownlint-cli@0.44.0`，
  仅豁免 MD013 长行和 MD025 frontmatter/H1 标题重复；修复后 8 份文档 PASS（exit 0）。
  初次系统 Node 12 与最新版检查器不兼容，未计为 lint PASS；检查器仅通过 npm 缓存取得，
  不修改项目 dependency/lockfile。已有研究文档的 EOF 不在检查或编辑范围内。
- 编辑器诊断：5 份文档无错误；3 份正式 design 文档保留已有 frontmatter/H1 的 MD025 提示，
  本次没有删除 frontmatter 或修改全仓 lint 配置，不声称编辑器诊断全部清零。
