---
doc: design
title: "存储与仓拓扑 — 产品源码 · Storage Durable · Notebook · Snapshot"
status: current
summary: "OC 的源码/声明、中心 durable authority、个人 Notebook 与任意文件快照有意分开：one-creator 是产品与声明仓，OC_STORAGE_ROOT/durable/git 是只向远端推送的中心数据仓，oc-notebook-bus 是独立双向个人知识库；Desk 与 Hermes Provider Home 不建 Git，分别走全量/白名单 snapshot。分仓判据仍是分发面、敏感度、写入模型与恢复故障域。"
canon: repo-topology
adrs: ["0113", "0112", "0110", "0098", "0096", "0072", "0082", "0049"]
last_reconciled: "2026-08-11"
---

# 存储与仓拓扑

> 本章回答“哪些东西是 Git 仓、谁能 clone、非 Git 数据怎样备份、坏了从哪恢复”。单个 store 的
> 精确地址与 authority 看 [`storage-plane.md`](storage-plane.md)。
>
> **生产状态：** 新 durable Git 已在目标根初始化并通过 secret gate 形成首个本地 commit，但尚未配置
> 离机 remote；snapshot 根也尚未配置。下文是 current 机制，不表示生产恢复门已经通过。

## 0. 一句话

**仓不是目录分类工具；是否分仓由分发面、敏感度、写入模型与故障域共同决定。**

最广分发的产品源码不能携带最敏感的中心数据；任意二进制与 provider-native state 也不能为了“看起来
统一”被硬塞进 Git。

## 1. 三个现役 Git authority

| 仓/工作树 | 关系 | 装什么 | 谁拿到 |
|---|---|---|---|
| `one-creator` | 产品本体 | 代码、协议、架构/ADR、`goal/core`、`project/core`、`team/core` 等随产品 review 的声明 | 开发/执行机按信任级别 clone；暴露机只读 |
| `$OC_STORAGE_ROOT/durable/git` | 中心数据 authority 的单向备份工作树 | Memory、Work Unit/Backlog、Project 运行注册、platform、ledger、activation、DB recovery export | 运行时只在核心实例；远端只作备份/灾备恢复 |
| `oc-notebook-bus` | 独立双向同步 | 人写给人的个人知识库 | 核心机与个人编辑端 |

另外两个常被误叫“仓”的对象不是 authority 仓：

- `oc-cockpit` 是从本仓 `cockpit/` 产生的 outbound 投影；publish 当前停用。修改永远发生在本仓源目录。
- `oc-work-bus` 已退役；Work/Backlog authority 已位于 Storage `work.unit`，不再有跨机过程文件总线。

旧 `oc-brain-bus`/`hermes-home/.git` 也随 Storage cutover 退役：新 Provider Home 不带旧 `.git`，OC
中心数据进入独立 durable Git，Hermes provider 内容改走白名单 snapshot。恢复时不能再 clone 一个仓
覆盖整个 Hermes Home。

## 2. 非 Git authority 与备份通道

| Authority | 为什么不直接进 Git | 备份/恢复通道 |
|---|---|---|
| `state/tenants/<principal>/oc.db` | WAL、事务与并发机器写 | 写时一致 recovery export 进入 durable Git；恢复后做 schema/integrity/语义校验 |
| `durable/desks/<principal>` | 任意文件、二进制、容量与 churn 不适合提交历史 | Desk 全量可校验 snapshot（含 trash metadata） |
| `providers/hermes/home` | 上游 native state 混合可恢复、可弃与 secret | 停写后的 provider 白名单 snapshot；secret 独立恢复 |
| `cache/` · `derived/` | 可丢弃/可确定重建 | 不备份，恢复后重建 |
| `recovery/legacy/providers/hermes` | 短期 adoption quarantine | 仅观察期 rollback；不是正常备份，最终需单独裁决清理 |

Snapshot 必须位于 `$OC_STORAGE_ROOT` 外，格式为可检查的 `snapshot.json + payload/`。同一块物理盘上的
第二个目录只能防误操作，不能防磁盘故障；生产恢复门要求离机或独立故障域目标。

## 3. 四种关系，方向不能反

### 3.1 产品源码与声明：多人 review

`one-creator` 的 Git 是开发协作 authority。声明与实现共同 review/revert；运行数据不能为了复用这条
远端而被提交进本仓，否则任何 clone 都获得中心私域数据。

### 3.2 Durable Git：单向上行备份

`$OC_STORAGE_ROOT/durable/git` 的本地工作树是运行 authority，remote 是备份副本：

```text
local authority --commit--> local HEAD --push--> remote branch
                                            └── ls-remote 相等后写 verified receipt
```

- 日常方向只有 local → remote；不在活跃 authority 上自动 pull/rebase。
- push 前做 secret scan 与 divergence 检查；远端不等于本地时 fail closed。
- 仅有 cached `origin/<branch>` 不算成功；Doctor 要求实际 `ls-remote` 验证产生的 receipt 与当前
  HEAD/branch 一致且足够新。
- 灾备恢复从 remote clone 到**空根**，再恢复非 Git store；不能覆盖活跃工作树。

### 3.3 Notebook：个人双向同步

`oc-notebook-bus` 的作者与主要读者是同一个人，可在核心机和个人编辑端双向 push/pull。它不与 OC
Memory、Desk 或 Provider Home 合并；三者 owner、读法与分发面不同。

### 3.4 Snapshot：版本化不可变恢复件

Desk snapshot 是全量；Provider snapshot 是 policy 白名单。两者创建后立即校验 manifest，恢复只允许
写入不存在的空目标。Snapshot 不是运行时总线，也不能被业务逻辑读取。

## 4. 凭证与出境纪律

| 面 | 凭证原则 | 不能做 |
|---|---|---|
| `one-creator` remote | 每机按信任分权；暴露机只读 | 把 Storage 数据或生产 secret 提交进主仓 |
| durable remote | 只给核心备份 writer 的 repo 级凭证 | 把 token 写进 tracked config、把 remote 当在线数据库 |
| Notebook remote | 个人 SSH/受限凭证 | 与团队执行数据混仓 |
| Snapshot target | 独立故障域、最小读写权限、必要时外层加密 | 放在 Storage 根内、把 `.env`/token 混进普通快照 |
| Provider secret | 独立 secret manager/加密离线介质/人工 runbook | 依赖 Git ignore 当加密机制 |

Provider profile 是状态隔离，不是文件系统沙箱；任何能执行本机工具的 Hand 都不应被假设为“看不到同机
明文凭证”。根本防线是最小挂载、最小权限与凭证独立存放。

## 5. 灾备恢复顺序

恢复必须在临时空根演练，顺序固定：

1. clone `one-creator`，取得代码、声明、layout 与恢复工具；
2. 创建空 `$OC_STORAGE_ROOT`，clone durable remote 到 `durable/git`；
3. 校验 layout 与 activation 记录，但不因记录存在就跳过数据检查；
4. 从 recovery export 重建每个 principal 的 `oc.db` 并跑 integrity/语义校验；
5. 从最新 Desk snapshot 恢复每个 principal Desk；
6. 从 provider snapshot 恢复 Hermes 白名单，再从独立 secret 通道补凭证；
7. 重建 cache/index/profile 等派生物；
8. 跑 Storage Doctor、Brain 全测、Provider contract 与业务 smoke；
9. 比对 Project/WorkItem/Record/Memory/Desk/cron 的语义 inventory 后才允许启动写者。

如果只有本地 commit、只有 snapshot manifest、或只有“脚本 exit 0”，都不等于恢复成立。完成门是空根
恢复后的语义一致。

## 6. Provider 删除演练

将 `providers/hermes` 在停写状态移出测试根后：

- Project、WorkItem、Backlog、Memory、Project Intent、Desk、platform 与 Cockpit 业务状态必须仍可用。
- 只有 Hermes 外部入口、Hermes cron、private memory/session 应显式不可用。

任何 OC 业务对象随 Provider 消失而 not-found，都说明 provider 边界仍未真正拆开。

## 7. 不变量

1. 最广分发面与最敏感内容不能同仓。
2. 产品/声明 Git、中心 durable Git、个人 Notebook 是三个 authority，不能互相冒充。
3. Durable remote 只出不进；push 成功以远端 ref 验证 receipt 为准。
4. Desk 与 Provider Home 不因“都要备份”就强塞 Git；各走适合内容形态的 snapshot。
5. Snapshot 在 Storage 根外；离机恢复与本机回滚是两种故障域。
6. `oc-cockpit` 是投影，`oc-work-bus` 和旧 `oc-brain-bus` 不再是现役路径。
7. secret 有独立恢复通道，普通备份遇到 secret 必须 fail closed。
8. 空根 restore drill 才是备份完成证据。

## 8. 相邻章节

| 想知道 | 去哪 |
|---|---|
| Store、介质与 activation | [`storage-plane.md`](storage-plane.md) |
| Hermes snapshot 白名单与挂载 | [`brain-home.md`](brain-home.md) |
| SQLite export/rebuild | [`runtime-storage-plane.md`](runtime-storage-plane.md) |
| 真实生产 preflight 与操作顺序 | [`storage-custody-convergence-spec-and-plan.md`](../briefs/storage-custody-convergence-spec-and-plan.md) |

---
*维护：仓、remote、snapshot 或恢复故障域变化时就地更新本章并刷新 `last_reconciled`。*
