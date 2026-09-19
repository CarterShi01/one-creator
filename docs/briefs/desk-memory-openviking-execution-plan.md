---
doc: brief
title: "Desk/Memory OpenViking 执行与验收计划"
status: implementation
last_reconciled: "2026-09-18"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# 执行与验收计划

[详细设计](desk-memory-openviking-detailed-design.md)为设计合同；沿现有 api/application/domain/adapters、冷装配、Storage 公共出口、owner-local deploy 与分层验证实施。Notebook 不在范围内。
当前 **implementation / local-verified：唯一 OpenViking 正文 / core required，本地实现已删除**；不声明全仓 PASS。
2026-09-18 用户明确要求实际删除迁移后的旧代码，覆盖 9/17 保留本地模式的结论，不藏 legacy。
当前范围与待验证项见[9/18 证据](../evidence/desk-memory-local-retirement-2026-09-18.md)；
[9/17 验收证据](../evidence/desk-memory-openviking-2026-09-17.md)仅代表历史版本。
旧实际数据未删除，生产未迁移、未部署，无 commit；不将历史 PASS 继承为本轮结果。

## 2026-09-17 实施基线（历史）

- master d7fa922a7；已存在 Cockpit/部署等并行改动，不重置、不清理、不覆盖。Git 只经 WSL Ubuntu。
- Docker Server 28.4.0 可用；原版 OV v0.4.20 镜像已取得并固定 digest；项目 uv Python 3.14.7 可运行 Contexture。模型与生产部署未执行。
- 研究文档只作背景，不把旧索引-only建议当限制；9/18 进一步要求唯一远端正文运行实现与实际删除旧代码。

## 执行切片

| 步骤 | 范围 | 验收 / 停止条件 | 当前状态 |
| --- | --- | --- | --- |
| P0 | 详细设计、执行清单、并行工作保护 | 边界/失败/权限/容量明确 | 已写并随实施收口 |
| P1 | Desk-owned Workspace rename | 无旧内部引用；ProjectWorkspace不变；Desk/HTTP/编译通过 | 已实现；旧源删除阻塞已解决，Desk/domain layout 通过 |
| P2 | Storage OV HTTP client、scope、锁、unknown 错误 | 冷构造无I/O；字节安全、越界/超时/并发反例 | 已实现；有限 busy 重试、credential binding、unknown 阻写已补 |
| P3 | Desk/Memory/Task/Project适配与共享装配 | 单一正文源；权限/归档/CAS/回收保持；Notebook不变 | 已实现；含 MCP/HTTP scoped search 与 Cockpit 显式搜索 |
| P4 | required 部署、layout/activation、离线 fresh/copy/verify | 四旧 stores recovery/normal_read=false；不读Notebook | layout、Ops 6 artifacts check、deployment plan、startup catalog 33 项 PASS；生产与全自动 OVPack restore 未完成 |
| P5 | 原版镜像集成＋现有回归＋框架检查 | 模拟测试与真实服务证据区分；错误逐项修复 | 109 tests PASS；后续 retirement 独立 5/5 PASS；原版 18 scenarios / 2 unittest、复制 1 unittest、完整后端架构 PASS；其他阻塞见下方 |
| P6 | 文档现状、生成合同、最终报告 | 代码完成与生产启用/模型质量边界诚实列明 | 9/18 文档回填定向实测，contracts、role map generated/check PASS；不声明全仓 PASS |

## 2026-09-18 退役与本地验证

| 范围 | 已落地边界 | 验证结果 |
| --- | --- | --- |
| 旧实现删除 | 本地 Desk engine/OC DeskFactory、MarkdownMemoryRepo、TaskContextStorage、projectDeskContext 删除，不藏 legacy | 核心 7 个生产文件 + 3 个旧测试 WSL 验证删除、无旧 imports；旧文件/导出 absent 测试 PASS |
| 本地迁移退出 | context_cutover 迁向本地 writer/CLI 删除；移除无人用 MemorySearchRepository/search_work_memory 与旧 unsupported on local 分支 | 无 local fallback；verification manifest 5 PASS，全 E2E 仍阻塞 |
| 共享机制保留 | [Desk errors/ref](../../storage/desk_contract.py)、[tree inventory](../../storage/tree_inventory.py)、[file recovery](../../storage/file_recovery.py) | 纯合同不是 legacy engine；文件/恢复定向回归 PASS，其他 FS/SQL/Notebook/Goal/Project Git/notes/resources 保留 |
| 唯一应用图 | ApplicationServices 唯一 OV；缺 content 注入仅 OpenVikingStore(config=None) 冷句柄 | cold 无网络/DB/FS 初始化且正文拒绝；HTTP/MCP 公开合同保留 |
| 真实入口 | build_service_host/automation 读取完整 OV 配置 | legacy 地址 runtime 拒绝、automation 同 store 且拒 local、no-config HTTP 503 PASS |
| Catalog/Ops | 四旧正文 stores recovery/normal_read=false；OV core required project | layout、deploy plan、Ops checks 与 operations PASS；运维模板仅追加 required 配置，不改旧行 |

应用与调度在迁移/verify 期间保持停服，不能“保持 local”。binding active 不代表复制完成，
更不代表允许业务启动；旧实际数据保留，清理数据需要另行授权。

### 已完成运行

- 统一 **109 tests PASS / 85.325s**：48 provider + 34 operations + 16 business + 7 search + 4 retirement。
随后新增 1 项 E2E seed，retirement 独立 **5/5 PASS / 3.635s**，不是单次 110。
seed 真实入口及输出走 fake HTTP，不是原版 live。
- 固定 digest 原版 **18 scenarios / 2 unittest PASS / 111.775s**，含 no-config HTTP 503。
fixtures 零付费，仅验证协议/存储，不证明质量。
- Panel build + **8 tests PASS / 193ms**；最终文案修改后 UI **3 tests PASS / 18.7s**；原业务 **12 checks 全 PASS**。
- FileStore 26、layout API 31、schema 34 stores / 12 red checks、Desk 纯合同 3、tree inventory 3、
final files 7、backup 13、doctor 5、verification manifest 5 全 PASS。
- SQL 冷装配 **2 targeted PASS / 48.702s**，Notifications 断言 16→17；不是 SQL full suite PASS。
- contracts **293/150/20/18**、domain **19×4**、owned boundary **578 sources / 57 exceptions**、
role map generated/check、Ops **6 artifacts check** 与 deployment plan 全 PASS。
- 完整后端架构 **20 modules / 8 edges / 0 legacy paths PASS**；startup catalog **33 项 PASS**，临时 index 未改真实 index。
- 原版服务 copy/resume/verify **1 unittest PASS / 19.503s**；Python AST 85 文件、文档链接 112 项、删除 10 文件、定向 diff check 均通过。

### 剩余项

- 全 E2E 未跑通：`check-system-e2e` 报 `coverage manifest schema unsupported`；并行 schema 已改，
`node --check` stack PASS 不代替 E2E。
- UI 最终重跑已通过；此前 full build 缺 handbook props 的旧阻塞未覆盖。
- SQL full suite 初跑 19 项有 2 fail / 1 error：cold 已修并 targeted PASS；剩余 auth
`SqlAccountProjects` 无 `repository`、baseline migration 16 而 test 15 的现有 Account/Notifications
合同漂移仍保留，与正文退役无关。registry preflight 29/30，missing 4 account/notification tables 旧问题未解。
- 生产未部署、旧数据未删、无 commit；生产环境/ACL/恢复演练与全自动 OVPack restore 仍未完成。

完整分层结果见[9/18 证据](../evidence/desk-memory-local-retirement-2026-09-18.md)。

## 实施纪律

1. 单片完成立即验证，再进入下一片；失败最多三轮针对同错误修复，不降低安全测试以换绿。
2. 更新已有共享文件前重读当前内容，只作定向补丁；不复制外部 provider 源码，不手改派生产物。
3. 模型协议夹具仅证接口/存储行为，不声称语义效果或真实token费用通过。未知写结果、8 MiB binary传输限制、模型故障与恢复必须明确测试/标识。
4. 数据少只简化迁移流程，不豁免权限、不删除未清点数据、不改变Notebook或Project原生工作区。
5. 没有生产凭据/目标就不猜测地址、不复用未批准密钥；持续完成所有本地可执行工作，最终只将真实外部依赖列为阻塞。

## 2026-09-17 执行记录（历史，不作为 9/18 验收）

- P0：已读取现行 Module/Composition/Integration/Verification 约定；检查脏工作区；原版镜像获取成功；uv Contexture 导入成功。
- P1：已新增 `oc_app/modules/desk` 四层与 `oc_app/capabilities/desk`，公开 `DeskAPI/DeskActor/DeskApplication`；bootstrap、HTTP provider、Desk/身份/Storage 回归引用、facts/capabilities、模块枚举、custody owner、E2E 路径和文档锚点已定向更新。ProjectWorkspace、执行 workspace refs、外部 desk refs/URL、storage health 方法/URL 均保持；未改 provider、Notebook 或 Cockpit 环境/前端文件，未 commit/push。
- P1 历史删除工具阻塞已用 forward-slash patch 解决；旧 workspace 源文件已退役，不再列为 pending。
Desk 与 domain layout 检查通过。早期不存在的 `check_module_domains` 入口失败不算验收，
采用实际 [domain layout 检查](../../tools/verification/check_domain_layout.py)，未降低门槛。
- 派生产物由主代理生成；[role map generator](../../tools/architecture/generate_mcp_role_map.py)
与 [Ops generator](../../ops/generate_runtime.py) 的 `--check` 已通过。
当日合同为 **293 tools / 150 HTTP routes / 20 facts / 18 edges**；9/18 独立复核亦已通过，见上方当日记录。
- P2/P4 最终 fake 组 77 PASS（48 provider + 29 operations），另有 P3 business 16 与 search 7，
合计 100 PASS；只合计这三个独立组，不把真实服务 scenario 与 unittest 数混加。
- 真实固定 digest v0.4.20：P2 raw 1 项历史 PASS（约 16 秒）；P3 content 13 + live HTTP search 5
共 18 scenarios，由 2 unittest 执行，105.858 秒 PASS；P4 real copy 1 PASS，15.749 秒。
含 raw root、ACL bounds、8 MiB/64 MiB、Task/Project/source 验证，模型仍为 loopback 协议夹具。
- 后续修复已覆盖仅 batch write 写前 confirmed path_busy 的有限重试、未知 pending 阻写、
credential hash binding，以及 operator evidence + 原 known-after acknowledge；不支持 blind-clear。
主代理已确认上述修复后的终端结果：77 tests / 55.742 秒、16 tests / 29.487 秒、
7 tests / 3.967 秒均 PASS；完整后端 architecture PASS（20 migrated modules、8 edges、0 legacy paths）。
19 个有效四层模块与架构目录计数 20 的差异来自旧 workspace 下仅剩的本地 pycache/空目录，
已只读确认没有残留非 pyc 文件；不为清理缓存改动检查器或清除并行文件。

## 2026-09-17 工程收口与未通过门（历史）

以下 PASS/阻塞为当日记录，不代表 9/18 删除旧实现后的结果；本轮以主代理重新验证为准。

- 前端 full build 被并行既有 `SystemTopBar` props 缺 `handbookHref` / `handbookTitle` 阻塞，
不覆盖该修改线。原本缺失的 oxlint binding 已通过 npm 临时缓存隔离安装绕过：Node 22.14.0、
oxlint/native binding 1.71.0，沿用项目配置，对 11 个搜索相关文件 `--max-warnings 0` PASS。
仅为两条刻意拒绝控制字符的正则加定向说明，不改变行为或全局规则，不改依赖/锁文件。
- Panel build + 8 tests 再次 PASS；Playwright 3 个新增 UI tests PASS；前端 architecture/CSS checks PASS。
- 后端 full architecture 已完成 PASS；role map/Ops `--check`、domain layout 与 contracts 亦通过。
- 最终分层结果已回填[证据](../evidence/desk-memory-openviking-2026-09-17.md)。工作区仍有多条并行修改，
未创建冻结快照、commit 或 push；不把当前结果表述为整个脏工作区全量 PASS。
代码完成不等于生产上线；实际私域地址、批准模型/key、clean deploy 环境、停写/ACL/恢复演练仍待满足。
- 全自动 OVPack restore **not done**；8 MiB 附件上限、下载后 byte budget、4096 nodes / 64 MiB
目录核验、无多主机 writer、fake 语义模型不证明质量均是已知限制，不混作测试失败或已实现承诺。
