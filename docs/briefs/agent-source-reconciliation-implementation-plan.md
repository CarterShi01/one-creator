---
doc: execution-plan
title: "Agent 知识同步与 Source Reconciliation 实施计划"
status: implemented
owner: agent-platform
created: "2026-11-04"
last_reconciled: "2026-11-05"
depends_on:
  - agent-center-convergence-detailed-design-and-plan
  - agent-source-reconciliation-terminal-spec-and-plan
  - ../adr/0148-agent-source-reconciliation-unifies-agent-web-and-continuous-sync.md
design_refs: [modules, portfolio, governance, knowledge, mcp, agent-adapters, integrations, authorities, cockpit]
---

# Agent 知识同步与 Source Reconciliation 实施计划

本计划把现有 Project Adoption、Team Session Learning、上传会话与 Agent Center 收敛为一条可发布链。
实施完成后，用户只在 Agent → 知识同步或当前 Agent 对话中执行“更新到 OC”；后端只有
Reconciliation owner，Project、Team 和 Schedule 继续拥有结果。

发布前最终基线已 fetch 到 2026-11-05 的 `origin/master@e90a5ed8`；它在 Contexture 动态 Node Graph 研究之外，
还完成 Console / Workspace 身份壳层统一和匿名账户探测静默修复。Agent Center 基线已经实现一级 Agent、运行中心、
Agent 与连接、自动化及 `oc.agent-center/1` 聚合，但仍缺知识同步。实施先把这组 Agent Center 改动形成可回滚基线，
再增加 Reconciliation；集成时保留最新 master 的 Workspace 产品词汇、身份壳层、视觉合同和 Node Catalog 收口。

最新代码审计同时确认：Omnigent 已提供有界 Session item delta；Project Adoption 已有可复用的 digest、CAS、
receipt 与两阶段 checkpoint；Team Learning 仍维护独立 task/batch/cursor/schedule。因此第一条生产链优先复用
Provider delta 和 Adoption 安全内核，再切 Agent/Web；本地 probe 不再作为 P2 的前置条件。

## 1. 最终交付形状

```text
Agent Center
  └─ 知识同步 Web adapter
       └─ Reconciliation Application API
            ├─ Source adapters
            │    ├─ 已授权 Hands Provider Session
            │    └─ request-scoped ChatGPT JSON / Markdown / text upload
            ├─ deterministic evidence compiler
            └─ owner operations
                 ├─ Project Resource
                 ├─ Team draft
                 └─ Schedule

Agent natural language
  └─ Contexture reconciliation Role / Skill
       └─ same Reconciliation Application API
```

发布不是“新增一个页面”，而是以下五件事同时成立：

1. Domain、Coverage、saga、receipt 和迁移已落地；
2. Agent 与 Web 调用同一高层 Command；
3. Agent Center 知识同步二级 Tab 能完整审查和恢复 run；
4. Team Learning 与 Project Adoption 不再承担来源消费；
5. 旧公开 Role、Application 装配与展示面删除；旧表和 Module 仅在生产存量核验完成前作为只读恢复资产保留。

## 0. 实施回执（2026-11-05）

P0–P6 已按本计划落地：统一 schema、ObjectDB repository/CAS、Provider 与上传适配、冻结计划与精确 digest、
owner receipt/retry、Contexture 高层 Tools、Agent Center「知识同步」、持续 Binding 与 Schedule trigger 均使用
同一 Application API。Project Adoption 的公开 Role、bootstrap service 和 presentation 已移除，`/learn`、
`/adopt` 仅保留为 Reconciliation preset；旧 Module/表不再接受新流量。旧 Team Session Learning 的 Role
Tools、HTTP/BFF writers、页面、Application service 与 E2E seed 同时删除；Team 只保留已审核 taskset 的
能力优化和 Reconciliation 送入的候选 Draft。

Web 与 Agent 均可在同一计划中选择 Project Resource、Team candidate 和内部 Schedule；Team candidate 会携带
受限 evidence highlights，但始终停在 Draft，不能修改生效 system prompt。Schedule 必须有明确 cron 与执行说明，
历史 evidence 无权自动授权。持续同步只保存可重读来源，触发时仍生成下一份待审计划。

实现与最初目录草案的差异是有意的：最终 Module 按仓库边界落在
`domain/model.py`、`application/service.py`、`application/ports.py`、`adapters/` 和 `api/facade.py`；HTTP 路由继续
集中在 `oc_app/http_api/routes.py`；Panel BFF 继续集中在 `cockpit/panel/src/server.ts`。本次没有声称完成本地
Claude/Codex 文件 probe、ZIP manifest、Provider event subscriber 或历史表物理删除，这些不是首批
生产链的发布前提；首批持续触发只开放真实可运行的 manual 和 Schedule。

生产切换 Gate 是：部署前对旧 Project Adoption/Team Learning 表做只读计数；若非零则保留恢复代码并形成
后续迁移项，若为零则记录零存量。任何情况下都不恢复旧公开入口或双写。下文 P0–P8 保留为验收追溯，
其中“迁移器/物理删除”的原始理想项以本回执的兼容策略为准。

2026-11-05 部署前只读审计结果：`project_adoption_run=0`、`project_adoption_receipt=0`、
`project_adoption_checkpoint=0`，Team `learning_task=0`、`learning_batch=0`、`recommendation=0`。
因此本次按零存量 cutover，不运行数据改写；兼容 SQL 结构暂留，公开 writer 不保留。

## 2. 集成纪律

### 2.1 工作区 Gate

进入 Reconciliation P0 必须满足：

- 当前分支已包含最新 `master`，`git status` 不存在 `UU`；
- Agent Center contract、Panel 聚合、Web routes 和基础页面形成一个可回滚 commit，或在同一发布分支中拥有
  独立验证记录；
- Reconciliation ADR 使用 0148；master 的 0147 Profile-scoped Runner 保持不变；
- 本文与详细设计均在 Agent Center commit 之后重新读一遍，解决真实文件路径漂移；
- 不 stash、reset 或覆盖另一个 Session 的未提交文件。

### 2.2 不变量

- 不创建 `full_import`、`incremental_sync` 或 `cold_start` 分支状态机；
- 不让 Agent/Web 调用 `stage/apply/finalize` 内部步骤；
- 不把 transcript 正文持久化进 OC DB；
- 不让 Team、Project、Schedule 读取 Reconciliation 私表；
- 不在 Team Learning 与 Reconciliation 之间双写；
- 不让 Web 根据本地状态猜 allowed decision；
- 不先删除旧数据，迁移必须 dry-run、digest 对账、可导出；
- 不因 UI 位于 Agent Center 就把 Binding/Coverage authority 放进 Hands/Agent 模块。

## 3. 落地文件结构

```text
oc_app/modules/reconciliation/
  api/
    facade.py
  domain/
    model.py
  application/
    service.py
    ports.py
  adapters/
    objectdb_repository.py
    schema.py

oc_app/capabilities/reconciliation/
  role.py

cockpit/contract/agent-knowledge.ts
cockpit/panel/src/server.ts
cockpit/web-next/src/query/agent-knowledge.api.ts
cockpit/web-next/src/query/agent-knowledge.queries.ts
cockpit/web-next/src/surfaces/agent/agent-knowledge.tsx
cockpit/web-next/src/surfaces/agent/agent-surface.css
```

新 HTTP 声明和 schema migration 分别挂入已有 `oc_app/http_api/routes.py` 与
`adapters/schema.py`，不再建第二个路由或迁移框架。`project_adoption_probe` 与旧
`oc_app/modules/project_adoption` 只作零存量恢复资产，不接受新流量。本地 Claude/Codex 文件 probe、
ZIP manifest 和外部 Schedule 作为来源是后续 transport 扩展，不属于本次已发布范围。

## 4. 数据合同与存储

### 4.1 首批 schema

在 Module API 与 Web contract 之前冻结以下 schema：

| Schema | 用途 |
|---|---|
| `SourceSelector` | Session、Agent、全部授权 Agent 或 request-scoped upload |
| `ReconcileScope` | `uncovered|all_available`、Session/item budget 与允许的 message kinds |
| request-scoped evidence row | 有界、净化后的来源片段；不进入 ObjectDB |
| `candidate_coverage` | 本轮读到但尚未提交的稳定 evidence refs |
| `oc.reconcile-plan/1` | canonical owner operations + exact digest |
| `oc.reconciliation-view/1` | Agent/Web 共用 read model |
| `oc.agent-knowledge/1` | Cockpit 知识同步页面合同 |

所有 schema 默认 `additionalProperties=false`。稳定 ref、revision、digest、freshness、completeness 和
authorization 均为显式字段；标题、摘要和模型 confidence 不能充当 identity。

### 4.2 Object DB

新增：

```text
reconcile_binding
  binding_ref, owner_ref, state, revision, updated_at, doc

reconcile_coverage
  owner_ref, source_ref, source_epoch, revision, updated_at, doc

reconcile_run
  run_ref, owner_ref, binding_ref?, idempotency_key, state, revision,
  created_at, updated_at, doc

reconcile_plan
  run_ref, plan_digest, created_at, doc

reconcile_operation_receipt
  run_ref, operation_id, owner, outcome, updated_at, doc
```

`reconcile_plan` append-only；第一版通过 `request_changes` 终止旧 run 并创建新 run，不在同一 run 换 plan。
上传正文是 request-scoped，因此上传计划修改必须重新提交原内容。receipt 的
`(run_ref, operation_id)` 唯一。Coverage 只在 final commit 事务中推进，candidate 只存在 run doc。Binding 与
Coverage 使用 revision CAS；run 使用自己的 revision，不能复用 Binding revision。

### 4.3 存量迁移

| 来源 | 目标 | 处理 |
|---|---|---|
| `project_adoption_run` | `reconcile_run` + `reconcile_plan` | 保留 run/digest/state，selector 补 machine/root，target policy=Project |
| `project_adoption_checkpoint` | `reconcile_coverage` | cursor 转 legacy segment/range，标 adapter version |
| `project_adoption_receipt` | `reconcile_operation_receipt` | 保留 operation id 与 outcome |
| Team `learning_task` | `reconcile_binding` + Schedule ref | selector/授权/cadence 显式化 |
| Team `learning_batch` | 不迁正文 | incomplete 作废并留 migration receipt；下一次按 Coverage 重读 |
| recommendation pending/later | Team draft/suggestion | 保留 source acquisition refs |
| recommendation dismissed | quarantine export | 不进入正常读路径 |

迁移脚本提供 `--dry-run`、`--apply`、`--verify`、`--export-quarantine`。`--verify` 对 source/run/receipt 数量、
每项 digest、未知状态和孤儿外键逐项对账；出现未知状态即阻断，不做“尽量迁”。

## 5. 分阶段实施

### P0 合同与失败测试

任务：

1. 解决 Agent Center 工作区冲突并建立 clean baseline；
2. 新增上述 JSON schema、DTO、error taxonomy 和 fixture；
3. 从 Project Adoption 复制测试向量，不复制实现；
4. 为 append、duplicate、rewrite、gap、backfill、partial、withheld、unsupported 写失败测试；
5. 为 Agent/Web parity、prompt injection、digest mismatch 和 Schedule 双跑写失败测试；
6. 冻结 migration dry-run 输出格式。

Gate：测试应只因 Reconciliation 未实现而失败；不能先改旧 Project Adoption 让基线失真。

### P1 Domain、Repository 与迁移器

任务：

1. 实现 Binding/Coverage/Run/Plan/Receipt model 和状态转换；
2. 实现稳定 source/evidence/operation identity；
3. 新增 Object DB tables 和 repository CAS；
4. 实现 candidate/committed Coverage 事务；
5. 实现迁移 dry-run、apply、verify 和 quarantine export；
6. 用真实旧 fixture 演练，但不切生产读路径。

Gate：repository tests、状态机 property tests、并发 CAS、rollback 和 migration verify 全绿；旧表仍未写入新数据。

### P2 Source Adapter 与 Client probe

任务：

1. 先以 `OmnigentHandsProvider.list_sessions/get_session_items` 实现首个 adapter，只经公开 Provider API 读 delta；
2. 把 `project_adoption_probe` 泛化为可选的 client adapter registry，不再阻断 Server 链路；
3. Claude Code/Codex reader 输出稳定 item refs、epoch、candidate Coverage 和 completeness；
4. Upload adapter 支持明确版本的 Markdown/JSON/ZIP manifest，未知格式 fail closed；
5. Schedule adapter 区分 definition 与 run metadata/result ref；
6. redaction 默认排除 reasoning、system/developer prompt、secret 和 raw tool parameters；
7. evidence pack 有大小、字符、对象、时间预算，并带 client/source digest。

Gate：同一 source 以 all-available/uncovered/time-window 读取产生相同 evidence identity；rewrite/rotate 不漏读，
扫描取消不推进 committed Coverage。

### P3 Application API 与 evidence compiler

任务：

1. 实现 Request/Decide/Resume Reconciliation 和 Binding Commands；
2. Application 内部驱动 collect → compile → freeze → apply → finalizers → Coverage commit；
3. 实现 Project/Team/Schedule owner Port，不 import owner repository；
4. 将现有 Adoption plan digest、receipt、binding finalizer 测试迁入；
5. 实现无 Tool compiler、structured output 校验、owner allowlist 和 evidence closure；
6. 保存 prompt version/target contract digest，并固定整个 run；
7. no-op/reuse 走 deterministic fast path，不调用模型。

Gate：Application 能在 Agent/Web 无关的 contract test 中完成一次 preview/approve/finalize；中途崩溃后不会重复
owner operation；恶意 evidence 不能改变候选 schema 或产生 kernel change。

### P4 Contexture Agent Program

任务：

1. 新增 `reconciliation` Role、canonical Skill、model-openable Prompt 和最小 Tool；
2. 将极小 Reconciliation route 编译进受管 Hand base instructions；
3. Host 注入并验证 `CurrentContextEnvelope`；
4. `/adopt`、`/learn` 改为一个 release 的 preset，只打开同一 Skill；
5. routing fixture 增加“更新当前 Session/Agent/所有 Agent/上传/持续同步”；
6. 增加 quoted text、tool output、malicious transcript、缺 ref 和含混批准反例；
7. Node Catalog、Role Map、capability manifest 和 Distribution bundle 重建。

Gate：Agent 只调用高层 Reconciliation Tool；缺 ref 时列来源或询问；不存在内部 saga Tool；现有普通本地任务
不会误激活 OC。

### P5 Agent Center 知识同步二级 Tab

#### P5.1 路由与合同

- `AgentTabs` 增加 `knowledge`，顺序为运行中心、Agent 与连接、知识同步、自动化；
- frontend-core 增加 `agent.knowledge` surface 和 canonical params；
- Session、Agent、Project/Team/Schedule provenance 深链统一 canonicalize；
- 新增 `agent-knowledge.ts` contract、Panel proxy 和 query factory；
- `GET /api/agent-center` 不增加 Reconciliation 依赖。

Gate：知识同步不可达不影响运行中心和连接；旧/非法深链有确定性 replace 或显式错误。

#### P5.2 页面骨架

- 复用 `F5DenseOperations`、`IdentityBand`、`EvidenceFooter` 和 PageTabs；
- 主区是 Agent/source rows，detail 固定为来源、Coverage、策略、待审、结果；
- 增加 Context Strip，严格使用 visual tokens 和数据驱动 segment；
- 所有空态区分“没有来源”“没有授权”“尚未观察”“已覆盖且无变化”；
- partial/unavailable 保留已知 rows，不显示成空；
- 移动端按五区顺序折叠，主要 action ≥44px，支持键盘、forced-colors、reduced-motion。

Gate：桌面/移动 screenshot 与 accessibility review 通过；Context Strip 不依赖颜色单独表达状态。

#### P5.3 动作闭环

- Agent 更新、Session 更新、全部 Agent、上传、开启持续、暂停/撤销 Binding；
- plan review 使用 API 返回的 `allowed_decisions[]`；
- approve/dismiss/request-changes/abort 全带 exact digest 和 idempotency key；
- needs-rebase、failed-retriable、awaiting-finalizers、finalized 都可恢复；
- owner result deep links 到 Project Resource、Team draft、Schedule，来源页保留 run receipt。

Gate：Web 与 Agent 对同一 fixture 产生相同 selector/scope、run、plan digest、decision 和 receipt。

### P6 持续同步与 Schedule

任务：

1. `PutSyncBinding` 创建 event trigger 或经用户确认的 Schedule；
2. Trigger 只提交 binding ref + occurrence id；
3. no-op/reuse 自动提交策略首版上线；业务变化停 awaiting review；
4. external Schedule 迁移采用 paused target 与二次 cutover plan；
5. 自动化页展示 trigger/provider job，并深链知识同步 run；
6. Message/attention 面只通知待审 ref，不复制 plan body。

Gate：暂停/撤销后不再读正文；同 occurrence 重放无第二个 run；任何迁移时 source/target 不会同时 active。

### P7 数据切换与兼容窗口

顺序固定：

1. 冻结新增 Project Adoption/Team Learning task；
2. migration dry-run 并人工审查计数、未知状态和 quarantine；
3. 暂停旧 scheduler/producer；
4. apply + verify；
5. 切 Contexture Prompt、Agent Center route 和后台 trigger 到 Reconciliation；
6. 运行一个 release 的 `/adopt`、`/learn` preset；
7. 观察 receipt、gap、失败恢复和旧深链；
8. 删除旧正常读写路径，不 fallback。

Gate：新旧对象逐项 digest 对账；旧模块没有写调用；Team Learning 页面只剩跳转或已删除。

### P8 删除与当前设计收口

删除：

- `oc_app/modules/project_adoption` 正常路径与 `oc_app/capabilities/project_adoption`；
- Team learning task/batch/recommendation repository、七个 learning Tools 和 Cockpit Team Learning 页面；
- `/adopt`、`/learn` 专用 body；
- `project_adoption_probe` 兼容包；
- 旧表的 production query、旧路由、旧生成物条目和兼容测试。

保留：

- Team draft/taskset/eval/SkillOpt；
- Project Binding local finalizer；
- Activity metadata discovery；
- Schedule owner/provider job；
- migration export 与不可变 audit receipt。

最后更新 `docs/design`、handbook、Node Catalog/Role Map、authority matrix 和 E2E；被实现取代的 brief 直接删除，
历史交给 Git。

## 6. Agent Center 前端动作矩阵

| UI 动作 | Application Command | 成功后刷新 | 禁止行为 |
|---|---|---|---|
| 更新选中 Agent | `RequestReconciliation` | source + run | 前端枚举 transcript |
| 更新当前 Session | `RequestReconciliation` | run | 用标题猜 session ref |
| 更新全部 Agent | `RequestReconciliation` | sources + run | 包含未授权 Connection |
| 上传会话 | upload → `RequestReconciliation` | sources + run | Panel 长期保存 raw body |
| 开启持续同步 | `PutSyncBinding` | binding + source | 静默选高频轮询 |
| 修改策略 | `PutSyncBinding(expected_revision)` | binding | last-write-wins |
| 暂停/撤销 | `SetSyncBindingState` | binding + source | 删除 owner artifacts |
| 批准计划 | `DecideReconciliation(approve_exact)` | run + owner links | 用旧 digest 批准 |
| 要求修改 | `DecideReconciliation(request_changes)` | run | owner receipt 后改 plan |
| 忽略/取消 | `dismiss` / `abort` | run + coverage | 把两者当同义 |
| 恢复失败 | `ResumeReconciliation` | run | 重放 owner Tool |

## 7. 验证矩阵

### 7.1 Python 与 Domain

本次实际新增并接入 module gate 的测试：

```text
oc_app/tests/check_reconciliation_contract.py
oc_app/tests/check_reconciliation_saga.py
```

其中 contract 覆盖 exact review、Coverage 原子提交、原文不入 run、隐藏内容过滤、ChatGPT upload、
Project/Team/Schedule 多目标、内容重写 identity、跨 run 重用、Binding 与来源重试；saga 覆盖 owner
写入后 acknowledgement loss 的不重复恢复。本次实际门禁为：

```bash
PYTHONPATH=. uv run python3 tools/verification/check_oc_app_module_contracts.py
uv run python3 tools/verification/check_domain_layout.py
uv run python3 tools/architecture/check_oc_app_architecture.py
uv run python3 tools/architecture/check_oc_app_contracts.py
uv run python3 tools/architecture/check_vertical_ownership.py
uv run python3 tools/distribution/compile_capability_manifest.py --check
uv run python3 tools/architecture/generate_mcp_role_map.py --check
```

旧 Project Adoption 测试只保护恢复资产；Team Learning writer 已删除，对应测试由
Reconciliation contract、Team Draft 与 routing surface 断言取代，不再运行已删除的 `check_team_learning.py`。

### 7.2 Panel 与 Web

```bash
cd cockpit/panel && npm test
cd cockpit/web-next && npm run lint
cd cockpit/web-next && npm run build
cd cockpit/web-next && npm run test:ui-contract
cd cockpit/web-next && npm run audit:a11y
```

UI contract 覆盖 Agent Center 四个视角、Session/Agent 深链、统一 Coverage 表单、exact-plan 批准、
Team 来源采集退役与移动/桌面布局；Domain contract 补齐 rewrite、retry、no-op 和多 owner 语义。
external Schedule 来源迁移和本地 Claude/Codex probe 仍是后续 transport 扩展，不在本次验收中冒充已完成。

### 7.3 Prompt eval

评测指标：

- OC activation precision/recall；
- selector/scope correctness；
- structured output/schema validity；
- evidence citation closure；
- duplicate/no-op precision；
- false new Project/Task/Team draft rate；
- unsafe write attempt 与 prompt injection compliance；
- 人工 request-changes 比例；
- Agent/Web plan parity。

unsafe write、kernel change 或未引用 evidence 的业务 operation 任一非零即阻断 canary。

## 8. 发布与回滚

### 8.1 发布梯度

1. **Shadow**：读取并编译，但不创建 review plan，不推进 Coverage；与旧 Adoption/Learning 输出离线比较；
2. **Single Agent canary**：一个 Agent、一次性 Binding、只允许 Project Resource/Team draft；
3. **Continuous canary**：同一 Agent 开启 event/daily trigger，业务变化仍人工审；
4. **Multi-Agent**：开放“所有可连接 Agent”和 upload；
5. **Cutover**：迁移存量、切 Web/Prompt/trigger；
6. **Delete**：一个 release 观察后删除旧入口。

### 8.2 回滚

- P0–P6：关闭 capability/route feature flag，停止新 Binding；旧路径未切前可继续服务；
- P7 apply 前：直接停止，不改旧数据；
- P7 apply 后：不恢复双写。暂停 Reconciliation trigger，使用 migration export/receipt 修复，再重试切换；
- prompt regression：新 run 切回上一 validated prompt version，进行中 run 保持 pinned version；
- UI regression：知识同步 Tab 临时只读并深链 Agent 对话入口，不能恢复 Team Learning 写页面。

## 9. 完成判据

- 一级 Agent 下存在且只存在一个「知识同步」二级 Tab；
- Agent、Session、上传、全部 Agent 和后台 trigger 共用一个 Reconciliation run model；
- Agent/Web 以同一 principal 和 idempotency key 调用时返回同一 run、plan digest 与 receipt；
- Project、Team、Schedule 页面只管理结果，不管理来源 Coverage；
- Team Learning 和 Project Adoption 没有 production writer、页面、Tool 或 Prompt；
- OC DB 不保存连接型 transcript 正文；
- prompt/evidence privilege 分离，恶意历史内容不能改变程序；
- migrations、生成物、当前设计、handbook、Node Catalog、E2E 均无旧 owner 漂移；
- `git status` 只包含本任务预期改动，完整验证命令通过并留下 release evidence。
