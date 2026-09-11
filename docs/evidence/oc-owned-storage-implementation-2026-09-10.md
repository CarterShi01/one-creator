---
doc: evidence
title: "OC 自有存储实施：P0 源码清单与隔离只读预检"
status: partial
last_reconciled: "2026-09-10"
source_commit: "107ae63f9d94f3f84bdf40423efed60913d2baca"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# P0：已实现代码；生产退出门仍阻塞

本页仅记录 P0 源码清单/写者/退役合同和隔离预检，不声称 P1/P2 或生产迁移完成。
依据：[执行计划 §3](../briefs/oc-owned-storage-execution-plan.md)、
[设计与范围](../briefs/single-host-storage-convergence-plan.md)、
[修改范围](../briefs/oc-owned-storage-change-scope.md)、
[源码盘点](../research/storage-inventory-2026-09-10.md)。

## 修改边界

- 分支 `refactor/oc-owned-storage-convergence`；WSL Git 核对 HEAD 与上述基线相同。
- 仅新增下列三个 Storage 文件及本证据；没有更改业务目录、Catalog layout 或部署声明，没有新增一级目录。
- 用户已有未跟踪文档及目录保持原样；未 reset/clean、commit/push、部署、停服务或执行迁移。
- 未读取真实环境文件、token、live DB 或 provider 内部。只读取 OC 源码、Catalog/unit 声明、文档和测试依赖。
- 最终全仓 Git 检查遇到其他工作区改动提示与 pager，因此终止该检查，改用四文件限定状态检查；不声称工作树干净或全仓 diff 校验通过，也未处理那些并行改动。

| 交付 | 内容 |
| --- | --- |
| [资源清单](../../storage/core/oc-owned-resources.json) | 53 个数据集；引用现有 26 个 OC Catalog store、38 个逻辑资源；SQL 分组覆盖源码全部 26 个表声明和 15 个业务 SQL Repository |
| [预检](../../storage/storage-ops/preflight_oc_owned.py) | 默认声明/unknown；显式隔离 source 才统计元数据；引用校验、去重、脱敏错误和阻塞结果 |
| [隔离自测](../../storage/storage-ops/selftest_oc_owned_preflight.py) | 临时夹具及冷启动审计；不执行业务/provider 模块 |

## 源码证据与退役清单

清单不是第二 Catalog 或 service registry：不复制 physical path，不进行运行时寻址；
`store_ids` 引用已有 layout，`evidence_groups.unit_refs` 引用已有 environment unit。
`external:*` 只是尚未纳入 Catalog 的旁路/native/安全配置盘点标签，不是新增 store 或部署服务。
默认逻辑资源及旧文件名用于解释源码，不能当作实际位置或已确认别名。

每项含 owner、authority 分类、源码 reader/writer、host 装配证据、介质/格式/敏感性、
备份 recipe/缺口、批次及退役门。writer 列包含 adapter 和已确认调用链，不代表运行进程枚举。
父容器的内容读写者还包括其子数据集的读写者；不能仅按父容器 Git 工具决定停写窗口。

| 必查旧入口 | 本轮源码确认与 P1/P2 后续要求 |
| --- | --- |
| 三套 SQL mechanics | ObjectDB、Hands、Messaging 默认同一 `store:oc.object-db`；不可按三套驱动统计三份库。保留 schema owner，移交 P2a 生命周期与 P2b UoW |
| Account overrides | `OC_PLATFORM_ROOT`；credential/device 显式 override 优先于 platform/Catalog；session secret 仅记录引用，不提供元数据扫描入口；只读 architecture 的 WAL/撤销门未验证 |
| Team Draft | active 手拼入口与历史 `oc_ledger` 映射分开登记；不假定二者相同或其中一份为空 |
| Usage 与游标 | event、gateway cursor、Hermes OC cursor 分项；sweep 的 at/results 是状态投影，不是事件去重 cursor；记录独立 path override、OTEL、CLI 和 host cron |
| 既有 provider 私有耦合 | OC Hermes collector 源码引用 provider usage 文件；只登记风险，没有调用 collector 或读取那些文件，不扩大本期权限 |
| Project legacy/native | 六文种缺文件/空 listing 的 fallback；notes/resources 动态路由；confirmed workspace 的 project-git 路由；Desk 旧 principal 入口。冲突、唯一内容和真实 native writer 仍未核实 |
| Notebook | native root 与 OC adapter、双向 Git 同步、外部编辑器分开；同步脚本不是灾备；保留 Markdown/Git/附件/trash，不迁 provider 私有格式 |
| Hosts / cron | API、独立 delivery、automation、usage/OTEL、suggestions/portfolio CLI、founder conditions/heartbeat、Notebook sync 均有源码引用；实际已安装 cron/其他机器写者未知 |
| 源码差异补正 | 历史 binding migration 读取 attempt 表但只更新 task-session；发布 suggestions 不等于读取已发布文件；Ops health receipt 独立于 Storage `derived.indexes`，另行登记 |

## 实际验证

运行平台：WSL Ubuntu，现有虚拟环境 Python **3.14.7**；所有一次性命令同步执行，Python 使用 `-B`。
系统 Python 3.10 未用于实现自测；未新增依赖。夹具显式使用 Linux 临时目录。

| 实跑入口 | 最终结果 |
| --- | --- |
| [P0 自测](../../storage/storage-ops/selftest_oc_owned_preflight.py) | **28 tests / OK**，退出 0；最终运行约 24.9 秒 |
| [现有 Catalog 自测](../../storage/storage-ops/selftest_layout.py) | **26 过 / 0 败**，退出 0；provider 项仅解析临时布局声明，不访问 provider 数据 |
| [默认预检](../../storage/storage-ops/preflight_oc_owned.py)，无参数 | 退出 **2**；`declarations-only`；53 datasets / 26 store refs / 38 logical refs；union 为 null；生产门 blocked |
| 编辑器诊断 | 三个新增 JSON/Python 文件无诊断错误 |

28 项涵盖：dataset 唯一性、缺/错 store/unit/resource/recipe/gate/source 引用与 Catalog 覆盖，
26 SQL 表源码匹配；环境毒化时不读取默认 root；缺 root/source 不创建且不假装空成功；
禁内容读/DB connect/network/activation/write/repair；同 DB 多数据集、父子目录、hardlink 跨 store 去重；
相同正文的独立文件不去重；冲突绑定拒绝；遍历/绝对路径/保留路径/symlink 根及祖先/叶子/交换竞态拒绝；
FIFO、跨设备、权限、数量上限、变化资源失败；敏感文件名/正文/异常值不输出；冷启动允许声明及依赖读取但禁止数据扫描。

早期测试迭代修正了测试假设：依赖包的 JSON Schema 枚举属于配置 I/O；
不能承诺只读元数据访问后 atime 完全不变；覆盖缺失测试应按 store 定位而非删最后一行；
脱敏断言应排除机密值而不是合法的环境变量名称。最终完整重跑如上，不把早期失败计为通过。

## 给 P1/P2 的接口

### 声明与结果

- 清单版本 `oc.owned-resources/1`；结果版本 `oc.owned-preflight/1`。
- `load_registry()` 读取固定源码声明，并用现有 `StorageCatalog` 校验引用；不展开其运行位置，不读取环境变量值。
- `validate_registry(document)` 验证 dataset 唯一性、闭合字段、store/resource/证据/备份/退役引用及完整 OC Catalog 覆盖。
- `preflight(validated_document, root=None, isolated=False, sources=())` 返回可序列化结果；调用方必须先验证清单。
- `resource_ids` 是多对多的盘点/测量关联，**不是物理实例 ID**；一个 SQL resource 不可按 table/dataset 重复备份。
- 结果中的 `datasets[*].blockers`、`resources[*].status/reason/size` 与 `selected_source_union` 可供 P1 作业预检消费；不要把 `registry_status=valid` 当作生产门通过。

### 显式隔离检查

CLI 仅接受 `--root`（绝对隔离目录）、`--isolated`（调用方确认隔离且静止）与可重复的
`--source RESOURCE_ID=RELATIVE`。例如资源 ID 可为 `store:oc.object-db` 或 `external:notebook-native`；
相对位置由受控夹具提供，不根据 live root、环境覆盖或 Catalog 模板自动发现。

- 无参数：只显示声明与 unknown。仅给 root：不检查存在性，不扫描。
- 给 source 必须同时给 root 和 isolated；同资源相同绑定重复时去重，不同绑定时报错，避免静默覆盖。
- 一次只接受一个资源的一份作用域绑定；多个 Project/principal/native root 应用独立受控运行记录，不自动枚举。
- 退出 **1**：非法参数或清单；退出 **2**：有效但 P0 仍阻塞（包括成功取得隔离元数据）；没有生产放行开关。
- 不提供 write/apply/restore/backup/sweep/env-file 等命令；无输出文件选项，不创建 root、DB、目标目录或迁移回执。

P1 应继续使用已有 SQLite backup、snapshot 和 owner recipe，在受控位置保存真实材料/加密/远端取回及恢复证据；
P2 应按同一 store/resource 引用接线，保留清单内 owner/schema、只读认证、UoW 和退役条件。
禁止将此 JSON 当作业务路径配置，或把隔离测量中的未知状态升级为生产已核实。

## 限制与未通过的门

- **53 个数据集的运行写者均未核实；11 项没有已确认源码主写者。P0 生产退出门没有通过。**
- 不知道实际 override 是否生效、容器挂载/别名/native root、已安装 cron、外部 Agent/编辑器、远端/密钥、完整恢复去向；不伪报已配置、无未知写者或可删除。
- 只用目录 fd、no-follow stat/scandir；普通文件不 open。输出文件数、目录数、逻辑字节、最大文件、最新文件 mtime 和隔离 root 可用空间；行数/schema/content comparison 始终未知。
- 仅 `selected_source_union` 按 device/inode 跨资源去重可汇总；各 resource 大小互相可能重叠。任一选中资源失败，union 为 null，不把部分计数称作总量。
- 逻辑字节不等于实际磁盘占用；reflink/压缩/稀疏文件、全局容量预算未验证。WAL/SHM 不自动发现或打开；需要统计 sidecar 时，应显式选择隔离容器目录。
- 遍历不是一致性快照，不能证明内容相同/冲突、库可恢复或目录没有业务写者；虽然拒绝已发现变化，无法全面检测并发原位修改。
- root/source 每级 symlink 拒绝，跨设备和已知 provider 目录拒绝；同设备 bind mount/恶意宿主不能仅由路径验证识别，隔离真实性必须由调用方保证。
- 内核/宿主可能更新访问时间；不声称 atime 不变。原文件内容与 mtime 的不变性及“文件不 open/不写”有隔离测试证据。
- metadata 模式在非 POSIX/no-follow 环境 fail closed；未验证 Windows 原生 ACL/文件系统语义。
- 未运行整套业务、P1 灾备、production WAL/权限或部署测试；真实数据比对与退役批准仍属于后续单独授权窗口。
