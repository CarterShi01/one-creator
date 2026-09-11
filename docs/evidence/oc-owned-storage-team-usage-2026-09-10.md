# P3b：Team + Usage 本地实施证据（2026-09-10）

## 1. 结论与边界

本批不是仅设计：Team 机器记录、Team/Project suggestions、Usage event / OC cursor / sweep status 已实现 SQL repository、显式装配与离线导入生命周期，并替换仓库内正常 JSON/JSONL 读写入口。已有 P0–P3a 未提交改动保留；未提交、推送、部署或执行生产迁移。

**本地代码验证与生产切换是两个结论。生产仍 BLOCKED**：没有读取真实 home、凭证、环境值或业务库，没有联系真实 provider / 远端；没有证明生产 writer 清单、备份恢复、来源重叠对账、停写、只读 quarantine、同代部署和 activation 已完成。Account 只读 WAL/SHM 生命周期阻塞保持不变，见 [P3a 证据](oc-owned-storage-account-schedule-2026-09-10.md)。

执行依据：[执行计划 §7/§9](../briefs/oc-owned-storage-execution-plan.md)、[事务证据](oc-owned-storage-transactions-2026-09-10.md)、[文件原语证据](oc-owned-storage-files-2026-09-10.md)。本批没有新增一级目录，没有合并 provider 数据库，没有改变 provider 引擎、schema 或私有格式。

## 2. 数据权威与分类

| 数据 | 本批权威 / 机制 | 文件边界 |
|---|---|---|
| Draft | `oc_team_draft`，逐记录 payload、存储 revision、快照 CAS | 原 JSON 仅显式导入；不再从全局 root 拼路径 |
| Ops run / routine / promotion | 三张 owner 表，同一事务保存 | 不再整份 JSON 主写 |
| Acquisition | `oc_team_acquisition`；保留业务 ID、revision、request_key、审批状态 | 原每任务 JSON 仅导入 |
| Learning task / batch / recommendation | 三张 owner 表，同事务保存 | 原 learning ledger 仅导入 |
| Reviewed taskset | `oc_team_taskset`，同 ID 同内容幂等，异内容拒绝 | `taskset_path()` 通过 FileStore 生成 mode 0400 的单向 provider 输入；SQL 不读回导出 |
| Team / Project suggestions | `oc_team_suggestion`，scope 为 `team` / `project:<slug>`，最新文档集合 SQL 主写 | 无 JSON 双主；Project 保留自身校验，使用注入 repository；目前共享 Team activation |
| Usage | `oc_usage_event` / `oc_usage_cursor` / `oc_usage_status` | 原 JSONL、OC cursor、sweep status 文件仅导入 |

实现：[Team SQL](../../oc_app/modules/team/adapters/sql_state.py)、[Usage SQL](../../oc_app/modules/team/adapters/sql_usage.py)。Team 是**逐领域记录**的 JSON payload，而不是把旧 ledger 当单个 SQL blob；本批未把每个嵌套字段完全关系化。

**正文分类的准确边界**：独立 Markdown、原生技能文件、人工声明、provider 产物没有迁入 SQL、复制或覆盖。原机器记录中内嵌的 Draft `body`、proposal、taskset intent/reference、learning 暂存 evidence 等字段随记录保真保留在 SQL payload；没有声称这些嵌入文本已全部拆成文件引用。若“正文不迁”要求连审批中的内嵌 proposal 文本也外置，则这部分尚不满足该更严格边界，需要 owner 明确内容引用和跨介质提交合同，不能据本证据批准该范围生产迁移。

## 3. Schema、事务与装配

- [bootstrap storage](../../oc_app/bootstrap/storage.py) 在历史 16 + P3a 2 条 migration **末尾**追加 `team.v1`、`usage.v1`。共 **20 migrations、48 owner 表 + 1 migration ledger**；旧 18 条的 ID/checksum 未修改。
- Team 11 表（含 authority），Usage 4 表（含 authority）；各自独立 activation marker。`initialize/upgrade` 只处理 schema，不激活数据集。未激活正常读写明确拒绝，不能当正常空库。
- 所有 SQL mechanics 复用 `storage.relational.SQLiteFactory`、显式借用 connection / UoW；不新增私有 sqlite connect、全局 factory 或构造时 DDL。
- Draft/Ops versioned snapshots 在 `BEGIN IMMEDIATE` 内比较 baseline 后逐行写；跨 factory snapshot 拒绝。冲突要求重新读取，不自动重试外部操作。
- `TeamSession` 是每次应用装配的显式同步事务能力：Acquisition 送审调用真实 Draft writer，共享同一活动连接；任一步失败全部回滚。不是进程全局 root/factory，不跨 `await`。
- Learning `control_task()` 的 scheduler 操作移到 SQL 事务之外；写回前重新比较观测状态。provider 成功而后 SQL 失败/冲突仍须对账；不承诺分布式原子性，也不自动再次调用 provider。
- [services](../../oc_app/bootstrap/services.py)、[operations](../../oc_app/bootstrap/operations.py)、[Automation runtime](../../automation/runtime.py)、[workspace runner migration](../../automation/migrate_workspace_runners.py) 显式传入同一 factory。旧 `Json*Repository` 名称仅兼容 alias，不保留 filesystem mechanics。
- Operations、Project suggestions、角色联邦查询、SQL heartbeat 传播已选择 runtime 的显式 database override；不重新猜 Catalog 默认库，也不放松 root/catalog/runtime 一致性检查。
- API/CLI/worker 从 composition 获取能力。`counts/events/state` 查询不 sweep；角色用量仍通过 Project/Work 应用查询联邦事实，不私读 provider 表。

## 4. Usage 身份、失败与查询合同

### 4.1 Pull

`(source, event_key)` 为事件唯一键。相同键相同 envelope 幂等；相同键异内容拒绝。source 是部署/来源命名空间，不是 event 内容 hash。

- gateway 默认 source 是配置 metrics endpoint 的 SHA-256 标识，可用 `OC_USAGE_GATEWAY_SOURCE` 显式覆盖；endpoint hash 仅用于来源身份，不用于合并事件。
- Hermes / OTLP 默认分别 `hermes:default` / `otel:default`，可由 `OC_USAGE_HERMES_SOURCE` / `OC_USAGE_OTEL_SOURCE` 配置。多实例、provider 切换或复用同一库必须分配正确 scope；不能把默认值当全局唯一生产身份。
- 拉取前读 `(revision, position)`，网络调用不持 SQL 写事务；写入时比较 generation，**事件和 cursor 同一事务提交**。失败不推进 cursor；过期并发结果拒绝。
- counter event key 是 generation + series key。缺失 series 保留旧位置；观测到下降时按 reset 从当前值计。采样间发生且未观测到的 reset / 来源缺口无法恢复，不能宣称 exactly-once。
- `commit_page()` 支持有稳定来源事件 ID 的可重放 page；不是 provider cursor 写入器，不修改 provider 自有 cursor。

### 4.2 Push / OTLP

没有稳定 producer event ID 的推送使用 UUID receipt，不按内容 hash 去重。因此两个相同 metadata 的合法调用计两次，客户端重试也可能重复。当前没有 durable push buffer。

`record()` 失败返回 false 并输出脱敏 ERROR，明确 `push lost; no exactly-once guarantee`；pull 失败输出 `cursor retained`。失败不能被吞成成功计量。OTLP 核心请求保持 fail-soft HTTP 200，但响应包含 `partialSuccess.rejectedLogRecords`；持久化失败不伪报摄取成功。测试覆盖真实 loopback HTTP，并关闭服务线程。

`ts` 为事件时间，`ingested_at` 为摄取时间；查询按 `(ts, source, event_key)` 确定排序。`page(after, limit)` 是查询分页接口，不是持续采集 offset；并发补入旧 `ts` 的事件应重新查询/做快照，不据此声称跨动态数据集无漏读。

### 4.3 现有 Hermes coupling（未扩大）

[Hermes collector](../../oc_app/modules/team/adapters/hermes_usage.py) 正常调用已有 `hermes.api.provider_client.skill_usage()` 顶层 wrapper，不打开真实 home。已有显式 synthetic-home seam 仅供自测，原 `--hermes-home` 正常 CLI 入口已退出。

该 wrapper 对应现有私有 metadata API，provider 内部仍可能依赖 usage sidecar；wrapper 自身仍读取其 provider URL/key 配置。本批没有修改 provider 内部、未读取真实配置、没有证明它已成为稳定公共协议。该旧 coupling 和 provider 配置捕获边界需后续 owner 独立治理；不能把“走 wrapper”写成彻底消除私有依赖。

## 5. 离线导入与切换

入口：[owner_storage CLI](../../oc_app/hosts/cli/owner_storage.py)，公共流程：[owner_import](../../oc_app/bootstrap/owner_import.py)。支持 `--dataset team|usage`；四步 `plan → apply → verify → activate`，缺省 operation 为只读 plan。目标 schema 必须预先显式初始化/升级；新部署也需单独 `--empty` plan 和审批激活，服务不会自动初始化空 authority。

### 输入合同

- Team：[converter](../../oc_app/modules/team/adapters/migration.py) 必需显式 `drafts`、`ops`、`learning` 文件；空类别仍提供有效空文档。可选 `acquisition:<id>`、`taskset:<id>`、`suggestions:team`、`suggestions:project:<slug>`。不扫描 live root，不推测两套 Draft 路径是别名。
- Team 校验版本、记录 ID/重复、Draft 状态、taskset 业务格式与引用、learning task 引用、promotion Draft 引用、acquisition request_key 冲突等；业务 payload revision 原样保留，SQL 存储 revision 从 1 建立。不是对所有历史嵌套字段的完整业务重演；未知历史格式/嵌套语义须 owner 审阅，不可凭语法通过自动认定业务合法。
- Usage：[converter](../../oc_app/modules/team/adapters/usage_migration.py) 必需一个或多个 `events:<declared-name>` 冻结 JSONL、`cutover` 文档；可选 `cursor:<runtime-source-scope>`、`sweep`。cutover 精确声明 `overlap_reconciled: true` 与 `cursor_scopes`，后者必须与输入 cursor 集合相同。
- 无 ID 历史事件身份为 **declared source + 冻结文件 digest + physical line position（从 1 开始）**。相同内容两行不合并；历史未知摄取时间用 `ingested_at=0` sentinel，不伪造迁移时间为事件发生时间。
- 同一文件路径/硬链接用多个 event alias 重复声明被拒绝；不同物理文件内容相同不自动合并。复制的重叠文件仍需要操作者判定，不能依赖内容 hash 猜身份。

### 拒绝与凭证

- 只接受显式绝对普通文件；nofollow、目录边界、读前后 stat drift、64 MiB 输入预算；不创建源锁文件，支持只读冻结源。
- 坏 JSON、重复 key、NaN、空白 JSONL record、未终止半行、metadata 类型错误均拒绝，不跳行、不静默补齐。
- source/schema/database/target drift、未审批 digest、冲突 ID、非空且不全量相等的目标均拒绝；不 append/覆盖冲突目标。全部等价重跑幂等。
- apply 中记录与 verified marker 同 UoW；故障回滚。verify 全字段比较，Usage 额外按 source/user/hour 比较事件数与 count 合计。
- activate 需要 approved plan digest、`writers_frozen` 和重新源/目标等价验证。source 不删除、不移动、不自动 chmod。
- stdout receipt 只有数据集、格式、整体 source/plan digest、行数和阶段，不含源路径、用户、事件正文或凭证。受保护 plan artifact 本身包含显式路径等控制信息，0600 独占创建，不可当公开 receipt 分发。
- `writers_frozen` 与 `overlap_reconciled` 是操作者确认，**不是自动证明实际停写/重叠对账**。生产必须保存独立 writer 清单和对账证据；不能用布尔值代替。

## 6. 旧入口退出与残留

| 旧入口 | 当前状态 |
|---|---|
| Team 四个 filesystem adapter | SQL alias；无默认文件读写 |
| Team / Project suggestion writer | 校验后写显式 SQL store，旧文件无 normal reader/writer |
| Usage JSONL 主写 / OC_USAGE_LEDGER | 正常路径退出；离线显式导入保留 |
| gateway / Hermes cursor 文件 | 正常路径退出；SQL generation + event 原子提交 |
| sweep status / heartbeat 文件消费 | sweep 写 SQL；[health_paths](../../storage/storage-ops/health_paths.py) 读 SQL，失败 probe 返回不健康 timestamp；[heartbeat](../../storage/storage-ops/learning_heartbeat.sh) 不再读旧 JSON |
| storage.paths 历史地址映射 / STATE_NAME 常量 | 仍保留兼容声明，不构成正常主写；不能据此删生产文件 |
| 外部 instrumentation、旧 cron、旧 deployment | 未在线盘点/停写，必须同代切换，禁止旧新 writer 混跑 |

[资源清单](../../storage/core/oc-owned-resources.json) 的旧 Team/Usage 条目改为 recovery/import-only，并新增 SQL authority 条目。它仍是源码清单，不是线上实例证据。旧源切换后须由批准流程只读 quarantine，保留窗口内不删除；新写出现后不能把旧 ledger 当安全回滚。

## 7. 测试证据

环境：WSL Ubuntu，仓库 `.venv/bin/python` 3.14.7；合成 `/tmp` SQL/JSON/JSONL、隔离 HOME/storage root，清理 OC/Hermes/Prefect 注入环境；无真实网络（仅 loopback fake HTTP）。所有批次同步等待退出，没有在运行期间修改被测文件。

| 批次 | 结果 / 范围 |
|---|---|
| [verify_oc_team_usage_batch](../../storage/storage-ops/verify_oc_team_usage_batch.py) | 最后专项运行 **17/17**；其中 [新增合同](../../storage/storage-ops/selftest_team_usage.py) **22/22**，46.101s |
| [verify_oc_files_batch](../../storage/storage-ops/verify_oc_files_batch.py) | 最后两项补强与清单更新后完整重跑 **SQL 51/51 + 文件业务 10/10**；含关系机制 26/26、事务 19/19、新 P3b 合同 22/22 |
| 静态审计 | 185 个 Python 文件 AST 通过；VS Code 定向诊断无错误；WSL Git 限定路径 diff --check 通过 |

原 SQL 50 入口和文件业务 10 入口没有删减；SQL 动态批次增加 P3b 合同后为 51。专项 17 入口保留 suggestions、Team drafts/ops/acquisition/learning/domain/assignment/selectors、operational hosts、Hermes boundary/topology、usage/gateway/Hermes/OTLP/sweep 原用例。Acquisition 原测试已从假 Draft list 改为真实共享 SQL Draft。

22 项新合同覆盖：18 migration checksum 冻结升级、未激活拒绝/无回退、Team 全类别导入与等价/重复/漂移、Usage source/user/hour 对账、半行坏行拒绝、重复路径/硬链接、非空目标、幂等键冲突与跨来源、page 重复/分页、event+cursor 故障全回滚、三进程 Draft/Acquisition/cursor CAS、缺失 series/reset/stale generation、push 丢失可见及不按内容去重、真实 Acquisition/Draft 共同回滚、taskset 导出破坏后重建、suggestion scope 隔离、root/env/显式 DB override 隔离、CLI 不采集/dry 默认/receipt 脱敏、健康状态 SQL 只读、OTLP HTTP partial failure。

调试期间真实失败没有隐藏：第一完整轮 SQL 48/51 暴露 Automation 漏 factory 及旧 migration 数量断言；修复后 51/51。增强轮 19/20 合同暴露 heartbeat 丢失数据库 override；修复真实装配而非绕开测试后 20/20。最后补强角色查询 override 与重复物理源，两项新增均通过。未减少任何旧用例以获得绿色。

**最终完整重跑已同步结束**：`TOTAL 51 PASSED 51 FAILED 0`；`FILE BUSINESS 10; FAILED []`。本轮关系机制 26 项耗时 89.592s，事务 19 项耗时 60.789s。最后专项为 `TEAM_USAGE TOTAL 17 PASSED 17 FAILED 0`、22 项合同全部通过。最后代码更改均在这些测试之前；测试后仅补本文结果，没有留下运行中的 batch、临时 HTTP server 或测试子进程。

Prefect 冷导入在临时 HOME 下仍可能输出目录创建 warning；测试通过不表示生产 Prefect 配置已验证。故障注入 OTLP 的 ERROR 是预期缺口日志，不是被隐藏失败。

未运行完整 E2E：仅更新 [seed 的 Team 注入](../../e2e/system/seed.py)，该脚本还有既有其他 owner 的历史接线/夹具，不把这次专项通过外推为全系统 E2E 通过。

## 8. P4 / Ops 接口与剩余门

可复用的已实现接口：`runtime.relational`、显式 `TeamSession` / repository connection、`UsageStore.page/read_events/read_state`、独立 owner import CLI、`runtime.files("team.operations")` 的 taskset 单向 export。Ops 应通过 owner API/只读 SQL adapter 汇总状态，不重新解析旧 JSON/私有 provider 表，不从查询路径启动采集。

生产前必须完成：

1. P1 真正备份/空目标恢复、所有 override 与 live writer/cron/instrumentation 盘点。
2. 冻结旧源，核对两套历史 Draft 路径、人工正文边界、taskset/provider 引用和所有未知嵌套记录语义。
3. Usage 逐来源/用户/时间窗对账，明确文件复制/历史与运行增量重叠、配置 scope、reset 观测盲区；无可靠 producer ID 的推送接受丢失/重复还是增设持久入口，需 owner 决策。
4. 同代部署、旧 writer 停写、源只读 quarantine；显式 plan/apply/verify/activate，观察新写和旧源无变化。工具不会替操作者伪造这些事实。
5. 保持 Account 只读挂载阻塞，不改 immutable/可写挂载掩盖；P4 native writer 协同、Desk quota/trash、legacy fallback 与第三方 owner 恢复流程继续独立处理。
6. provider 已成功但 OC SQL 写回失败的业务对账、Hermes 旧 private metadata coupling、完整 E2E 及更严格内嵌正文外置合同仍不能宣称完成。

以上未完成项是明确验收/上线边界；本地代码和合成回归通过不等于全量生产准入。