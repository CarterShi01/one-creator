---
doc: design
title: "Storage Catalog 与物理 custody"
status: current
summary: "Storage Catalog 以版本化 layout 将 store id 和 scope 参数解析到 OC_STORAGE_ROOT 下的受管路径，并统一执行边界、激活、健康、备份与恢复政策。"
canon_ref: data
last_reconciled: "2026-09-18"
owns: [storage]
---

# Storage Catalog 与物理 custody

> 当前源码 **local-implemented / production-blocked**。P0–P5/O1 的实施与最终测试见
> [统一状态](../../evidence/oc-owned-storage-final-status-2026-09-10.md)；不是线上迁移完成声明。

## 当前机制与生命周期

[StorageRuntime](../../../storage/runtime.py) 组合 Catalog、统一 SQLiteFactory/UoW、FileStore；
[bootstrap](../../../oc_app/bootstrap/storage.py) 单次配置并注册 21 条 owner migration（51 表+ledger）；Account recovery 使用追加的 `account.v2`，历史 20 条 checksum 不变。
Storage 不反向 import 业务；schema/行映射/消息 lease 仍归 owner。SQL 冷装配无 DB/网络/DDL，
显式 init/upgrade 后才允许正常连接，未知结构/版本失败关闭；没有构造时自动建库。
运行要求 Python >=3.12 且 SQLite 支持 NO_CKPT_ON_CLOSE；短连接最后关闭保留 WAL/SHM，
受控 PASSIVE/RESTART、autocheckpoint 与写入压力 admission 不等于硬磁盘 quota。
只读认证仍以 OS 只读挂载为最终边界；缺 sidecar 拒绝，不用 immutable 或可写挂载绕过。

Account/Schedule/Team/Usage 机器状态单主 SQL，独立 owner active marker 不由 schema check 代替。
带 Catalog 的 runtime.check 另外要求 `object-db` scope；旧 `context-files` 与 root identity
属于历史本地文件激活证据，不能激活当前 OV 正文；OV 单独验证配置、binding 与 readiness。
恢复换 inode 不能靠复制旧 receipt 自动激活。普通 FileStore 共享读只打开预置只读锁；缺锁拒绝，
安装/import 显式初始化；native writer 不受协作锁约束。

layout v2 的 ID/物理地址保持；旧 platform JSON、Usage、suggestions、Project docs 仅恢复访问。
Team 正常文件用途仅 SQL taskset 单向导出，旧兄弟文件仍待人工保留/导入，不得整树当 cache 删除。
分类更新不篡改旧 activation digest、不自动升级生产旧 layout/authority；现有 v1 升级合同保留，
新 SQL owner 和文件 scope 必须按批准计划独立验证。人工声明/native Markdown 保留，不隐式 seed SQL。

Project/Desk 中央写者经 OV owner adapter 共用 Desk quota/trash/CAS/audit 与真实 actor；
Task/Memory、Project notes/resources 与 Goal Context 正文同源；Notebook/native Project Git 保留原接缝。
Project notes/resources 位于 `content/projects/{slug}/{notes|resources}`，Goal 位于 `content/goals/{slug}/context`。
文件/provider 与 SQL/审计不是跨介质原子事务，需 owner 对账。
当前无 SQL 决定独立受管附件可见性的 consumer，不空建对象表/GC；未来引入必须补 staging/ref 合同。

防回潮与全量验证入口见 [Storage README](../../../storage/README.md)。

## 当前实现：OpenViking required 与本地正文实现退役

2026-09-18 用户要求实际删除旧正文实现，覆盖 9/17 保留本地运行模式的结论；生产阻塞仍未解除。
[公共出口](../../../storage/api.py) 暴露机制，Desk/Memory 的 owner adapter 与 bootstrap 完成接线；
不引入 Knowledge 母域或新 DB queue。OpenViking 是唯一正文 provider 与 core required project；
真实服务和 automation 拒绝 `local`、缺配置报错。未注入 content 的 `ApplicationServices`
只创建 `OpenVikingStore(config=None)` 冷句柄，首次正文操作 not-ready，无初始化 I/O 或本地 fallback。

Catalog 新增 `provider.openviking.home` 与 `provider.openviking.coordination`，当前为 34 stores；
历史 32 个 ID/地址与 SQL migration checksum 保留。原生 home 是 opaque authority，协调目录仅存
稳定锁、binding、pending 与 hash/metadata，不存业务正文。旧 Git 路径不代表 OV 的内部布局。

`desk.files`、`memory.global`、`project.memory`、`memory.task-context`、`project.notes`、
`project.resources`、`goal.context` 七个旧正文 stores
均为 `custody.role=recovery`、`normal_read=false`，保留 ID/路径只为离线恢复来源，不供业务读取。
仅 [OV operations](../../../storage/providers/openviking/operations.py) 可在停写窗口只读旧来源、
向 OV 执行 fresh/copy；不写回旧正文。旧实际数据未删除，不以删除代码授权清理数据。
本地 Desk engine/Factory、Markdown Memory、TaskContextStorage、projectDeskContext、迁向本地的
context_cutover writer/CLI 及三个专属 tests 已删除，不藏 legacy。
纯错误/ref 保留于 [desk_contract](../../../storage/desk_contract.py)，共享只读盘点移至
[tree_inventory](../../../storage/tree_inventory.py)，[file_recovery](../../../storage/file_recovery.py) 保留。
其他 FS/SQL、Notebook 与 native Project Git 不删除。Goal 与 notes/resources 的本地地址保留为恢复来源，
正文运行路由已唯一 OV，覆盖早期“不迁”结论。

单机全部 OC writer 必须共用同一物理 coordination/稳定锁与 endpoint/root/key binding；
锁内比较原始字节 etag 后保存、读回核验，不是 OV 原生 CAS，不支持多主机或绕过 OC 的 writer。
`credential_sha256` 只绑定本地配置身份，不证明远端 tenant/account 的认证或 ACL。
unknown 保留 pending 并阻断后续 writer；只有 batch write 被确认写前 `path_busy` 才有限重试。
受控 reconcile 需要停写、旧请求终止、provider 重启的 operator evidence，并只接受原 receipt 的
known-after；不是 blind-clear，也不自动完成 owner 多步骤恢复。

单文件 8 MiB；目录 move/对账 manifest 上限 4096 nodes / 64 MiB。源 plan 的 metadata 上限
10000 是另一边界。CLI plan、fresh/copy、verify 与 reconcile 已实现；required project 部署、binding active、
源 verify 与应用切换不是同一状态。自动化 OC 配置子树 restore 已实现并本地验证；
完整 Provider Home/auth/模型/watch/queue 灾备与生产恢复演练仍未完成，详见下方后续增量。
较早 9/18 退役批次为 **implementation / local-verified**：109 tests PASS（85.325s），后续新增 seed 后
retirement 独立 5/5 PASS（3.635s），不是单次 110；seed 正文走 fake HTTP，不是原版 live。
FileStore 26、layout API 31、schema 34 stores / 12 red checks、Desk 纯合同 3、tree inventory 3、
final files 7、backup 13、doctor 5、verification manifest 5 均 PASS。
SQL 冷装配 2 targeted PASS（48.702s，Notifications 断言 16→17）；SQL full suite 的
Account/Notifications 合同漂移与 registry preflight 29/30 的 missing 4 tables 旧问题仍保留。
role map generated/check、Ops 6 artifacts check 与 deployment plan PASS；运维模板仅追加 required
配置、不改旧行。startup catalog 临时 index 验证 33 项 PASS，真实 index 未改；完整后端架构
20 modules / 8 edges / 0 legacy paths PASS。全 E2E 仍被 coverage manifest schema 阻塞。
不声明全仓 PASS；未部署、未删旧数据、无 commit。分层结果见[9/18 证据](../../evidence/desk-memory-local-retirement-2026-09-18.md)；
[9/17 证据](../../evidence/desk-memory-openviking-2026-09-17.md)仅保留历史验证，不代表生产迁移/部署。

### 2026-09-18 后续增量：OC 子树备份恢复

[recovery.py](../../../storage/providers/openviking/recovery.py) 与 [pack.py](../../../storage/providers/openviking/pack.py)
接入 Ops 静态 `openviking-content` handler；recipe 归现有 `core.deployment.required_projects.openviking`，
不在 generated core stack 增加重复 unit。整棵配置 Resource 子树通过主 OVPack + `tasks`/`_system`
补充包 + 保留文件及 `.oc-meta` 下保留目录的 raw 材料覆盖。全部源字节、空目录、Desk metadata/trash
核验前后 union；`.relations.json` 公开 stat 探测存在则拒绝，生成 `.abstract.md`/`.overview.md`
包内验证但恢复可重建、不承诺字节相等。备份时发现的上游 tasks 漏项已修复，未删除测试。

恢复到不同 endpoint、同名 root 叶节点；远端 root 与本地私密恢复目标必须不存在。
私有 envelope/hash 锚定来源，不需源 key；import 前记录 `PENDING`，失败保留本地与远端状态，
全部公开 readback 前不激活。旧 OC bundle v1/SQL/Notebook 仍有效，旧本地正文仅恢复到 source staging，
当前应用使用前必须显式 reimport，无 local fallback。

最新已完成 **208 combined PASS / 126.344s**、真实 **4 unittest PASS / 241.453s**；
其余回归和限制见[执行计划](../../briefs/openviking-content-backup-parity-execution-plan.md)。
B0/B1/B2/C1/C2 local-tested，V1 in-progress；后续最终重跑/generator 待收口，旧 E2E schema、
SQL baseline/registry、frontend 阻塞未解决。不声明全量 PASS；无生产配置/keys、迁移、部署、真实数据删除或 commit/push。

术语索引：[principal](../glossary.md#principal)、[authority](../glossary.md#authority)、
[Task Context](../glossary.md#task-context)。

[Storage Catalog](../glossary.md#storage-catalog) 是逻辑存储地址簿。业务代码请求 `oc.object-db`
等正常 store id，并提供所需 scope；七个旧正文 ID 仅供显式恢复用途。Catalog 按
`layout.yaml` 解析绝对路径。业务模块不得读取 `OC_STORAGE_ROOT` 后自行拼接子路径。

## 1. layout 合同

每个 store 声明 authority、scope、path template、backend kind/format/versioning、custody role、durability、
normal_read、secret policy 与 recovery strategy。schema 和 validator 检查 id、模板参数、路径边界、scope
闭集和策略组合。

## 2. 路径与隔离

解析结果必须位于已验证根内；principal、project 和 unit 参数经过规范化，不允许绝对路径、父目录穿越
或符号链接逃逸。Task Context 按 project/Task 隔离。Desk 是 OV content 根下唯一的中央 founder 私有
逻辑树，不按 principal 建多棵树，也不能越出该根浏览任意文件系统。旧 durable Git Desk 仅留作恢复来源。
Project 多文种默认位于 Desk 的
`projects/<slug>/documents/<genre>`；显式选择 project-git 后，正文只在远端已确认 workspace。

## 3. 激活与健康

生产根需 activation receipt 证明 layout version 和数据 scope 已核验。Health probe 由显式 refresh 程序
写安全收据，Cockpit 只读收据，不在请求中遍历文件树或运行 Git/SQLite doctor。缺可靠信号显示
unavailable，而不是绿色。

## 4. 备份

Git authority（不再包含在线 Desk/Task Context 正文）、SQLite、Notebook 和 Provider Home 使用不同程序。
OC 托管正文当前按 OV 公开子树自动化恢复合同处理；opaque home 全卷灾备是独立范围，旧 Git 源仅作为离线恢复材料。
备份必须写到根之外的故障
域，包含可校验 metadata，并通过恢复演练证明可用；文件存在不是恢复成功。

OC [Ops recovery](../../../ops/recovery/README.md) 先 GPG 加密，再向独立私密 file 或**显式 SSH**
备份仓发布普通 Git payload；默认不启用网络，HTTPS/LFS 暂 unsupported。SSH 固定专用 identity 引用和
pinned known_hosts，禁 ambient config/agent/proxy/forwarding，clone 同协议白名单与累计进程 deadline。
新 ref 使用 empty-expected lease 原子创建，不覆盖竞争写者；实际 clone/hash、解密/owner restore 分层记证据。
receipt 绑定 transport/repo/hostkey/identity定位摘要，变更需显式 restore compatibility approval。
[网络验收](../../evidence/oc-owned-storage-remote-git-2026-09-10.md) 为真实 loopback SSH，
不等于生产离机恢复；生产 remote/key/维护窗口/远端ACL与配额仍须另行批准验证。

代码锚点：`storage/core/layout.yaml:3`、`storage/core/layout.schema.json:1`、
`storage/api.py:1`、`storage/validation.py:1`、`storage/storage-ops/doctor.py:1`、
`storage/storage-ops/backup_snapshot.py:1`。
