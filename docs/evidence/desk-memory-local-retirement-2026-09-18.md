---
doc: evidence
title: "Desk/Memory 本地正文实现退役：2026-09-18"
status: local-verified
last_reconciled: "2026-09-18"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# Desk/Memory 本地正文实现退役

2026-09-18 用户明确要求删除迁移后的旧代码，而非移入 legacy 或保留运行时开关。
此要求覆盖 [2026-09-17 历史证据](desk-memory-openviking-2026-09-17.md) 中保留本地默认正文与可选部署的结论。
历史证据与 research 不重写；本页记录新边界，不将历史 PASS 继承为本轮验收。

**当前：implementation / local-verified；定向本地验证通过，不代表全仓 PASS。旧实际数据未删除，生产未迁移、未部署，无 commit。**

## 1. 删除与保留边界

核心删除 **7 个生产文件 + 3 个旧测试文件**；WSL 已验证删除事实与无旧 imports，未保留 local fallback：

- 本地 Desk engine（原 `storage.desk` 模块）、OC 本地 `DeskFactory`、本地 `MarkdownMemoryRepo`、`TaskContextStorage`、`projectDeskContext` 已删除，不以 legacy 包保留。
- context_cutover 迁向本地正文的 writer/CLI 和三个专属 tests 已删除，不保留迁向旧后端的入口。
- 无人使用的 `MemorySearchRepository`、`search_work_memory` 与旧 `unsupported on local` 分支一并移除。
- 纯 Desk errors/ref 移至 [desk_contract.py](../../storage/desk_contract.py)，不是本地 engine。
- 共享只读 inventory 移至 [tree_inventory.py](../../storage/tree_inventory.py)，[file_recovery.py](../../storage/file_recovery.py) 保留，不为删除旧 writer 误删通用恢复机制。
- 其他 FS/SQL、Notebook、Goal、Project Git、notes/resources 与 Hermes native Home 不删除、不迁移。

现行正文实现见 [Desk OV adapter](../../oc_app/modules/desk/adapters/openviking.py)、
[Memory/Task Context OV adapter](../../oc_app/modules/memory/adapters/openviking.py)、
[OV store](../../storage/providers/openviking/store.py)。旧文件只作为删除事实记录，不再提供现行链接。

## 2. 应用图、冷装配与真实入口

- [ApplicationServices](../../oc_app/bootstrap/services.py) 仅装配 OV 正文；未注入 content 时仅构造 `OpenVikingStore(config=None)` 冷句柄，不隐式读取环境构造本地替代实现。
- 构造、Contexture compile/inspect 不初始化网络、业务正文、目录、锁、DB 或模型 I/O；冷句柄不是 ready。首次正文操作 fail-not-ready，不读取本地旧正文、不建空树冒充成功。
- [build_service_host](../../oc_app/bootstrap/service.py) 与 automation 的真实运行入口读取完整 OV 配置，拒绝 `local`，缺配置明确 error；未激活/不可达失败关闭。
- HTTP/MCP 公开 API、业务 ref 与 same graph 保留；权限、archive、managed document、Knowledge Promotion 仍由原 owner 解释，不新建 Knowledge 母域。

## 3. Catalog、部署与旧数据

[layout](../../storage/core/layout.yaml) 中下列旧正文 stores 保留 ID/路径，但均为
`custody.role=recovery`、`normal_read=false`：

| 旧 store | 当前用途 |
| --- | --- |
| `desk.files` | 冻结 Desk 来源，只读恢复/导入材料 |
| `memory.global` | 冻结全局 Memory 来源 |
| `project.memory` | 冻结项目 Memory 来源 |
| `memory.task-context` | 冻结 Task Context 来源 |

[OV operations](../../storage/providers/openviking/operations.py) 的离线流程读取上述来源；
fresh/copy 只向 OV 写入，不写回本地、不双写、不常驻同步、不删除旧实际数据。
通用 recovery、历史 snapshot/doctor 仍可检查冻结旧来源；其测试不是当前远端 OV 正文的备份/健康证明。
迁移/verify 期间应用和调度保持停服；fresh 拒绝非空源，copy 按 create-only 与 hash 核验处理。
首次 initialize 写 active binding 不等于 copy/verify 完成；完整校验、目标 root/ACL 与恢复方案
经批准后才可启动 OV 应用，失败不得切回已删除的本地实现。

OpenViking 已列入 [core required_projects](../../ops/environments/core.yaml)，是独立必需 project，
不靠 feature 开关选择正文后端。该声明不是生产 apply 证据，生产未迁移、未部署。
当前 34 stores、旧 ID/路径与 SQL migration checksum 保留；变更 custody 不自动升级历史激活证据。
运维模板只追加 required 配置，不修改旧行。

## 4. 本地验证结果

以下为 9/18 已完成运行的结果；不沿用 9/17 PASS，也不将独立运行合并成一次测试。

| 范围 | 结果与边界 |
| --- | --- |
| 统一后端回归 | **109 tests PASS，85.325s**：48 provider + 34 operations + 16 business + 7 search + 4 retirement；初跑旧断言已适配 |
| 新增 E2E seed 后的退役回归 | **5/5 PASS，3.635s**；在上述运行之后新增 1 项并独立重跑 retirement，不是单次 110 tests |
| 固定 digest 原版服务 | **18 scenarios / 2 unittest PASS，111.775s**，包含 no-config HTTP 503；与 fake HTTP seed 测试分开 |
| Panel | build + **8 tests PASS，193ms** |
| UI | 最终 503 detail 文案修改后 **3 tests PASS，18.7s**；定向 oxlint 3 个 JS/TS 文件 exit 0 |
| 原业务 checks | **12 个全部 PASS**：Desk/domain、Memory/append、Work/context/planning、Project/promotion、principal/http/context/application root |
| 文件与 Catalog | FileStore **26**、layout API **31**、layout schema **34 stores / 12 red checks**、Desk 纯合同 **3**、tree inventory **3**、final files **7** 全部 PASS |
| 运维回归 | backup **13**、doctor **5**、verification manifest **5** 全部 PASS |
| SQL 冷装配 | **2 targeted PASS，48.702s**；Notifications 计数断言由 16 更新为 17，不是 SQL full suite PASS |
| 合同与布局 | contracts **293 tools / 150 HTTP routes / 20 facts / 18 edges**，domain **19 × 4**，owned boundary **578 sources / 57 exceptions**，均 PASS |
| 派生与部署声明 | role map generated/check、Ops **6 artifacts check**、deployment plan 均 PASS；不代表生产 apply |
| 完整后端架构 | **20 migrated modules / 8 dependency edges / 0 ledger-owned legacy paths，PASS** |
| Startup catalog | **33 项 PASS**；临时 Git index 纳入新增 OV compose，真实 index 未改 |
| 原版服务离线复制 | copy/resume/verify **1 unittest PASS，19.503s**；测试容器已清理，不代表生产迁移 |
| 最终静态核验 | 改动 Python **85 文件 AST PASS**、文档 **112 links PASS**、删除 **10 文件 absent**、定向 `git diff --check` exit 0 |

新增退役测试验证旧文件及公开导出 absent、cold 无网络/DB/FS 初始化且正文操作拒绝、
legacy 地址 runtime 拒绝、automation 共用同一 store 且拒绝 local。
E2E seed 测试使用真实 seed 入口及其输出，但正文流量走 **fake HTTP**，不是原版 live E2E。
原版服务固定 v0.4.20 digest
`sha256:b9827753d035f4157b5b318865907fd18f738924ad6398c86feb1182f209825b`；
模型 fixtures 零付费，仅验证协议/存储，不证明语义质量或生产 ACL。

## 5. 剩余验证与已知阻塞

- **全 E2E 未跑通**：`check-system-e2e` 报 `coverage manifest schema unsupported`；已有并行 schema 改动，`node --check` stack PASS 仅证明语法，不等于全 E2E。
- **前端**：定向 UI 已完成最终重跑；此前 full build 的 handbook props 缺失旧阻塞未覆盖。
- **SQL full suite**：初跑 19 项中 2 fail / 1 error。cold 16→17 已修且 targeted PASS；剩余 auth 的 `SqlAccountProjects` 无 `repository`、baseline migration 实际 16 而 test 预期 15，是现有 Account/Notifications 合同漂移，与本次正文退役无关，仍保留为未通过项。
- **预检**：registry preflight **29/30**，仍报 missing 4 account/notification tables 的旧问题；startup catalog 已独立 PASS。
- **Workflow seams 全量审计**：现有 reconciler fixture 缺显式 `OC_STORAGE_ROOT` 而失败；不声称该全量审计通过。
- **生产**：私域网络/防火墙、批准模型与 key、UID/卷权限、clean 发布环境、停写清单、ACL/源目标核验与恢复演练均未完成；未部署、未删旧数据、无 commit。

OVPack 全自动 restore 尚未完成；8 MiB/文件、4096 nodes / 64 MiB 目录核验、
下载后 byte budget 与单机协作锁限制不因本次退役消失。
