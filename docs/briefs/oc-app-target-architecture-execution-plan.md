# `oc_app` 目标架构改造执行计划

> **状态：已被后续收口计划替代。** 早期波次与迁移证据保留；`http_api / machine_api / hosts /
> bootstrap / read_models` 的最终决策以
> [`oc-app-two-surfaces-one-application-api-plan.md`](oc-app-two-surfaces-one-application-api-plan.md) 为准。本计划把
> [`contexture-oc-app-target-architecture.md`](contexture-oc-app-target-architecture.md)
> 转换为可逐项验收的迁移波次。目标设计优先于本文；本文记录实施顺序、证据和删除条件。
>
> **基线：** `one-creator@c5daea9ee77039cf4ecd099b6f0673e27f3b38c0`，Contexture 使用仓库
> `../Contexture` 的 `origin/master`。当前 worktree 为 detached HEAD，实施不触碰既有未跟踪 E2E、
> `infra/`、`team/` 和 `external/router/` 目录。

---

## 0. 完成定义

只有下列条件全部有当前代码与测试证据时，本计划才完成：

1. 顶层存在 `bootstrap / hosts / capabilities / modules / read_models / platform / kernel`；
2. Contexture Capability 和业务 Module 按细分领域平铺，不存在聚合式 Portfolio/Knowledge/Operations；
3. 每个复杂模块采用 `api / application / domain / adapters`，简单折叠有明确批准和相同依赖规则；
4. Agent MCP 与 Cockpit REST 共用同一个编译 Runtime 和 Tool；
5. 特殊 Host endpoint 只调用 Module API；
6. Capability 只导入对应 Module API；
7. 跨模块只能导入公开 API，模块依赖图无环；
8. Domain 不依赖 Contexture、Application 或 Adapter；Application 不依赖具体 Adapter；
9. 所有写能力有 authorization、scope、approval、audit、idempotency 分类；
10. 每类事实有唯一 owner 和 authority，生产 dual-write 归零；
11. 外部副作用通过 Port/Adapter，长流程具备持久化状态、重试、幂等和恢复；
12. Team 使用 Contexture-native Profile declaration + typed projection，不复制 DomainProfile；
13. Infra 使用 typed declaration graph，结构校验、Domain 规则、Query 和 Observation 分离；
14. WorkExecution Controller 中的调度、恢复、HITL 和外部系统编排迁入 Execution Application/Domain；
15. Cockpit 聚合查询进入 read model 或领域 Query；
16. 旧 `oc_app/domains`、顶层 `use_cases/read_models/http/channels.py` 等旧形态按迁移台账删除；
17. 一次性迁移脚本、旧 assets、pycache ghost、过时文档和 migration ledger 清理完成；
18. 静态门、单元、合同、双 Surface、关键 journey 和真实部署验证全部通过；
19. `docs/design/` 已按落地事实更新，本文和被替代执行计划退役。

## 1. 实施原则

### 1.1 一次只切一个完整能力切片

每个切片必须同时覆盖：

```text
Capability ref / REST route / machine route
→ Module API
→ Application Handler
→ Domain rule
→ Port + Adapter
→ policy
→ tests
→ consumers
→ old source deletion
```

只移动文件、增加 wrapper 或保持两套 writer 不算完成。

### 1.2 代码架构与数据迁移分离

优先复用当前数据格式和 authority，在不改变落盘字节的前提下迁移代码边界。确需 schema/data migration
时单列步骤、备份、回滚和验证，不能夹在大规模 import move 中。

### 1.3 无生产双写

允许隔离环境差分测试和只读 shadow compare；禁止两个真实入口长期同时写同一事实。切换时全部消费者
共同转向新 writer，旧 writer 随切片删除或明确拒绝。

### 1.4 每波先立门再迁移

每个架构规则先写红例/绿例或静态检查，再迁代码。临时 allowlist 必须指向具体文件、写明删除波次，
不能扩展成永久豁免。

## 2. 权威台账

实施期间维护四张机器可读清单，放在：

```text
docs/work/wi_oc-app-target-architecture/
├── capabilities.yaml
├── facts.yaml
├── dependencies.yaml
└── disposition.yaml
```

### 2.1 Capability ledger 字段

```text
id · current_ref/route · target_capability · target_module
command_or_query · read_only · principal · scope · approval · audit · idempotency
consumers · parity_test · status · old_delete_target
```

### 2.2 Fact ledger 字段

```text
fact · owner_module · authority_kind · authority_location · writer
readers · transaction · cas/idempotency · projection · recovery
```

### 2.3 Dependency ledger 字段

```text
source_module · target_module · contract · interaction(query/command/event) · required_consistency
```

### 2.4 Disposition ledger 字段

```text
path · owner · action(keep/refactor/move/archive/delete)
wave · consumers · deletion_gate · status
```

## 3. 基线和持续验证

每波开始和结束记录：

```bash
git status --short --branch
uv run contexture check
uv run python -m oc_app.tests.check_application_root
uv run python -m oc_app.tests.check_single_facade_host
python3 tools/verification/check_domain_layout.py
python3 tools/migration/check_oc_app_layers.py
python3 docs/adr/scripts/validate-adr.py
```

随着新架构门落地，旧 `check_domain_layout.py` 和 `check_oc_app_layers.py` 要被替换为新目录规则，不能
为了维持旧绿灯阻止目标结构。

## 4. Wave 0 — 目标契约、台账和架构门

### 4.1 文档

- [x] 重写目标架构；
- [x] 补 Team/Infra 特殊规则；
- [x] 建立本执行计划；
- [x] 建立四张台账并填充当前 199 Tool、REST、machine endpoint 和主要事实；
- [x] 标记旧执行计划被本文替代。

### 4.2 新架构 fitness test

- [x] 新增 `tools/architecture/check_oc_app_architecture.py`；
- [x] 检查新顶层目录；
- [x] 检查 capability → matching module api；
- [x] 检查 module API/internal import；
- [x] 检查 Domain/Application/Adapter 方向；
- [x] 生成模块依赖图并拒绝 cycle；
- [x] 用 `check_oc_app_contracts.py` 检查编译 Tool、REST、machine route 和策略默认覆盖；
- [x] 为迁移期旧路径建立收缩式 disposition ledger。

### 4.3 验收

- 新 checker 对准备好的反例失败；
- 新结构空骨架不会被当成迁移完成；
- allowlist 每条有 owner 和删除 wave。

## 5. Wave 1 — Shell、Bootstrap、Host 和共享运行边界（已完成）

目标目录：

```text
oc_app/bootstrap
oc_app/hosts/{mcp,rest,machine,system}
oc_app/platform/{persistence,messaging,invocation,observability,local_tools,workers}
oc_app/kernel
```

步骤：

1. 将 `channels.py` 拆为 Bootstrap composition 和 typed `ApplicationServices`；
2. 将 `http/` 拆为 REST Host、machine Host 和 system Host；
3. 保持 Contexture compile once，MCP/REST 共用 Runtime/Index；
4. 建立 InvocationContext 和 CapabilityPolicy registry；
5. 建立 UoW/transaction 基础 Port，不改变现有 schema；
6. 建立 Outbox/Inbox 最小表和 worker 生命周期；
7. 现有 Tool 在迁移期可由 Bootstrap 同时装配，但不得新增旧 Channels repository 属性消费者；
8. 对 health/login/runner/distribution/hermes route 逐一分类 business Tool 或 special Host。

验收：

- import/compile 零 I/O；
- MCP/REST 同 Tool 同 Principal contract；
- 新 Host 不 import `modules/*/adapters`；
- Channels 对新 Capability 只暴露 Module API。

完成证据（2026-08-25）：

- `bootstrap/application.py` 和 `hosts/application.py` 实现 compile-once façade；
- MCP、REST、machine、system Host 已拆分，Account/Runner 特殊 Host 只调用 Module API；
- `platform/invocation`、`persistence`、`messaging` 已有 fail-closed policy、UoW、Outbox/Inbox 与 fencing receipt；
- `check_platform_boundaries`、`check_single_facade_host`、`check_runtime_http` 通过；
- 架构门拒绝 Host/Capability 越过 API 直接导入 Adapter。

## 6. Wave 2 — 叶子业务模块（已完成代码切换，旧兼容入口待 Wave 9 删除）

迁移顺序：

```text
Goal → Project → ProjectIntent → Account
```

每个模块步骤：

1. 建 `modules/<name>/api`；
2. 将现有 use case 拆入 Application Handler；
3. 将纯业务规则迁入 Domain；
4. 将 Repository Protocol 放 Application Port；
5. 将 ObjectDB/credential/external 实现迁入 Adapter；
6. 建 `capabilities/<name>` 并只依赖 API；
7. REST route 切到新 Tool ref；
8. 更新消费者为模块 API；
9. 删除旧 domain package；
10. 运行 Repository contract、双 Surface 和 parity tests。

模块特殊点：

- Goal：先作为完整模板 pilot；
- Project：membership/visibility 保持资源授权 owner；
- ProjectIntent：业务 approval 与普通写门分开；
- Account：credential verification 在 Adapter，identity 与 authorization 分离。

完成证据（2026-08-25）：

- Goal、Project、ProjectIntent、Account 均已建立细粒度 Capability 和
  `modules/<name>/{api,application,domain,adapters}`；
- Capability 只依赖同名 Module API；Project→Goal、ProjectIntent→Project、Account→Project
  三条实际代码依赖都只经过目标 API；
- Goal/Project/ProjectIntent 的决定规则已从 ObjectDB Adapter 提炼到 Domain，写路径为
  Application load→decide→CAS save；
- Account 的身份格式、角色/状态、密码与 last-active-owner 规则已进入纯 Domain policy，文件锁、
  scrypt、credential/session token 留在 Adapter；只读认证 Tool 不再写 `last_login_at`，登录 Host
  在认证成功后显式记录；
- Goal/Project 的 declaration YAML 当前是迁移期只读 compatibility shadow，不是第二 writer；
  ObjectDB 仍是事实 authority，shadow 的删除条件已写入 Fact ledger；
- 四模块的 Domain、Repository/CAS、Contexture、credential、HTTP/session 与 façade 回归通过；
- 旧 `oc_app/domains/*` 目前仅为 compatibility import，统一在 Wave 9 根据 disposition ledger 删除。

## 7. Wave 3 — Work 主链（代码切换完成；真实 Kanboard/Prefect journey 纳入最终验收）

### 7.1 WorkItem

- 迁移 Aggregate、Ledger、ExecutionPolicy、RuntimeBinding；
- `CreateWorkItem` 的 Work Unit/root binding 编排进入 Application Workflow；
- Project/Goal 存在性通过公开 API；
- CAS/idempotency 保持现有字节和行为。

### 7.2 WorkPlan

- 从 WorkExecution/Backlog 中识别 Plan、Task、Dependency、DAG 规则；
- 确定 Card DAG authority；
- 若 OC authority，建立 Plan Repository，Kanboard 退为 projection；
- 若保留 Kanboard authority，写进 Fact ledger 并禁止第二 writer；
- `commit-plan/reassign/subgraph` 切到 WorkPlan API。

### 7.3 Execution

- 拆 `work_execution/controllers/role.py`；
- 建 Execution/Attempt/Lease/HITL/Recovery typed Domain；
- Prefect、Card、Mailbox、Runner placement 全部成为 Port；
- `NextWork`、signal、heartbeat、pending/respond、recovery 成为 Handler/Workflow；
- WorkExecution 不再直接 import Team profiles、Prefect 或 Kanboard modules；
- Runner HTTP 迁入 `hosts/machine/runner.py`，只调 Execution API；
- 保持 stale flow、单租约、lost response recovery 和 HITL 测试。

验收：WorkItem → Plan → Claim → HITL → Resume → Complete → Accept journey 全绿。

完成证据（2026-08-25）：

- WorkItem 已成为第五个完整 `api/application/domain/adapters + capability` 切片；创建、更新、
  ledger、runtime binding、accept/cancel 均经 `WorkItemAPI`；
- 原 WorkExecution 已按事实 owner 拆为 WorkPlan（Card/assignee/DAG/root attachment）与
  Execution（attempt/lease/HITL/recovery/event）；稳定的 `work-execution/*` Tool ref 保持不变；
- `backlog/cards/graph` 已归 WorkPlan Adapter，DAG cycle/index/step-key 规则进入纯 Domain；
- `run/lease/mailbox/events/Prefect` 已归 Execution Adapter，Execution 只能经 `WorkPlanAPI`
  读取或改变 Card，不再 adapter→adapter 越界；
- 580 行旧 WorkExecution Controller 已删除为 compatibility export，旧 planning use case 也只转发
  WorkPlan API，不存在第二份 claim/HITL/DAG writer；
- WorkItem root provision、accept gate、cancel-subgraph 通过延迟 API 回调解决装配环，不再由
  Bootstrap lifecycle 直写 Card adapter；
- WorkPlan DAG/scope/role/root-provision、Execution Controller/HITL/mailbox、stale Prefect
  recovery、Runner HTTP/idempotency 回归通过；当前 authority 如实保留为 Kanboard + Prefect，
  未伪称已经迁入 ObjectDB。

## 8. Wave 4 — Team、Distribution、Schedule、AgentRun（代码切换完成；旧 assets/兼容壳待 Wave 8/9 清算）

### 8.1 Team 特殊迁移

- 将 `Profile(Role)`、Roster、Skills、Profile Tools 移入 `capabilities/team`；
- 建 `ProfileDescriptor` 和 `ProfileCatalog` SPI；
- `ContextureProfileCatalog` 从声明树投影 typed DTO；
- Squad/Assignment/Placement/Draft 进入普通 Team Domain/Application；
- WorkPlan/Execution/Distribution 只调用 TeamAPI；
- 清理 assets 中已失效治理脚本、reference vendor 和旧目录假设。

### 8.2 Distribution

- Profile 定义不进入 Distribution；
- Bundle/Target/InstallPlan/Receipt 独立建模；
- HTTP bootstrap route 分类后进入 Tool 或 special Host；
- 删除已退役六段 release pipeline 残留。

### 8.3 Schedule 和 AgentRun

- Schedule 通过公开 Command dispatcher 触发其他模块；
- Hermes 统一为 AgentRuntime Adapter；
- cron import 与 interactive run 使用同一 AgentRun API；
- 外部 run correlation、cancel 和 result 进入 AgentRun Domain。

完成证据（2026-08-25）：

- 37 个 `Profile(Role)`、Profile Skills/Tools、Profile body 与 Team runtime-type Hand 声明已物理迁入
  `capabilities/team`；`ProfileDescriptor` / `HandDescriptor` 是模块间唯一投影，Project、WorkPlan、
  Execution 与 gateway 不再读取或实例化旧 ROSTER；translation baseline 37/37 通过；
- Team runtime Squad 与 DraftDecision 已进入 `modules/team`，Capability 只调用 `TeamAPI`；旧
  `public_api.py` 删除，旧 package 只留 import compatibility；
- Schedule 的 founder/owner 防枚举规则进入 Domain，CRUD 通过 `ScheduleProvider` 与
  `ScheduleOwnership` ports；11 个稳定 Tool ref 只调用 `ScheduleAPI`；
- AgentRun 的 owner/project scope、事件 normalize/sequence、bounded replay journal、approval replay
  fence 和 restart metadata recovery 已进入 Module；Hermes HTTP/SSE/key 只存在于 AgentRuntime adapter，
  `/v1/agent-runs` Host 只调用 `AgentRunAPI`；
- Schedule 的立即执行已改为 `Schedule → AgentRunAPI → HermesAgentRuntime`，不再由 Schedule adapter
  直接持有执行线程；cron 与 interactive run 因而共享 AgentRun 边界；
- Distribution 的 immutable release、launcher、receipt 通过 `DistributionAPI`；special Host 只处理
  HTTP/auth/bytes，release catalog、audit sink 与外部 builder 均在 adapters；
- Team、Schedule、AgentRun、Distribution、gateway、Account-session、单 façade、Contexture、静态依赖
  与 199 Tool/44 REST/5 runner 合同门均通过。目标模块共 11 个、实际模块依赖边 10 条。

延后清算：Team governance/reference assets、`domains/*` import wrapper、旧 Schedule `run_now.py` 与
Distribution 外部构建流水线的 disposition 均保留到 Wave 8/9；它们不再是生产调用链事实源。

## 9. Wave 5 — 内容与工作空间

迁移：

```text
Memory → Notebook → Conversation → Workspace
```

- 内容 authority 和 Storage custody 分开；
- Domain 不处理物理路径；
- Markdown/Git/filesystem 全部为 Adapter；
- Desk、WorkUnit、Artifact 收敛到 Workspace；
- Notebook Vault 和 Team references 不留在 Python application package；
- Content Ingress 如确认产品化，作为独立模块和 Capability，不塞进 Conversation。

## 10. Wave 6 — Activity、Audit、Architecture、Infra

### 10.1 Activity/Audit

- Activity 只拥有有时效 Observation；
- Audit 使用统一 pipeline，业务 Tool 不手抄 audit；
- read model 和 operational projection 分开。

### 10.2 Architecture

- 保持只读派生系统模型；
- source refs 与当前目录一致；
- generated model drift 门恢复为绿；
- 不复制 Infra/Team truth。

### 10.3 Infra 特殊迁移

- YAML decode/JSON Schema 移到 declaration Adapter；
- Machine/HandSeat/Component/Expectation/Procedure/KnownGap typed 化；
- 建 InfraGraph、派生 Edge、Traversal、ProcedureDiff；
- 跨引用/唯一性/闭集进入 Domain；
- actual probe result 归 Activity；
- Infra 保持零运行时写口，变更以 patch/PR 表达；
- Team RuntimeKind、Infra HandSeat、Activity HandPresence 用稳定 ref 对齐。

## 11. Wave 7 — Cockpit read model 和政策闭环

- 建 `read_models/cockpit` projection store；
- snapshot、card detail、execution timeline、pending action 迁入明确 Query；
- Cockpit REST route 全部指向显式 Tool；
- 统一 authorization/scope/approval/audit/idempotency pipeline；
- policy checker 覆盖所有写 Tool 和 machine business endpoint；
- 删除 HTTP 层跨 Repository/外部系统现场 join。

## 12. Wave 8 — 删除和文档收口

- 删除空的 `oc_app/domains`；
- 删除旧 `controllers/models/use_cases/infrastructure` 路径；
- 删除旧 `http/channels.py` 形态；
- 删除 `roles/system` 或将仍有效内容迁成真实 Capability；
- Team/Notebook 大体积 assets 移出 application package；
- 清理 pycache ghost 和一次性 migration scripts；
- 重算 capability/consumer/fact ledger；
- 修复 `docs/design`、migration README 和生产脚本中的旧名；
- 删除被本文替代的旧执行计划或移入 research archive。

## 13. Wave 9 — 完成审计

### 13.1 静态和编译

```bash
uv run contexture check
python3 tools/architecture/check_oc_app_architecture.py
python3 docs/adr/scripts/validate-adr.py
```

### 13.2 测试层级

- Domain pure tests；
- Application Fake Port tests；
- Repository/Adapter contract tests；
- Capability schema/ref/policy tests；
- MCP/REST same-Tool tests；
- machine Host/API tests；
- Work 主 journey；
- Team catalog/placement；
- Infra declaration graph；
- Cockpit projections；
- crash/replay/dependency-unavailable recovery。

### 13.3 删除审计

```bash
rg -n "oc_app\.domains|from \.domains|/domains/" oc_app tools tests docs/design
rg -n "work_execution\.infrastructure|team\.profiles" oc_app
rg -n "brain-mcp|brain_mcp|agent-profile|citizen_reflect" \
  --glob '!docs/adr/archive/**' --glob '!docs/research/**'
```

每条命中必须是明确允许的历史说明，否则继续清理。

### 13.4 运行态

- 启动统一 Host；
- 用真实 token 分别经 MCP 和 REST 执行同一读/写能力；
- Runner 真实领取、heartbeat、HITL 和完成；
- Cockpit overview/detail；
- Outbox retry/replay；
- Prefect unavailable recovery；
- 观察窗口内无旧 writer/未知消费者。

## 14. 当前执行进度

| Wave | 状态 | 当前证据 |
|---|---|---|
| 0 | complete | 四本台账、199 Tool 动态对账、REST/machine coverage、架构红绿门已落地 |
| 1 | complete | Bootstrap/Host 所有权已迁移；compile-once、Invocation policy、UoW、Outbox/Inbox fencing 与 worker contract 已验证 |
| 2 | complete | Goal/Project/ProjectIntent/Account 完整切片与 CAS、HTTP/session 回归通过 |
| 3 | complete | WorkItem/WorkPlan/Execution owner 拆分完成，DAG/HITL/recovery/Runner 合同通过 |
| 4 | complete | Team native Profile projection、Distribution、Schedule、AgentRun 已切换；Team translation 37/37 |
| 5 | complete | Memory/Notebook/Workspace/Conversation 已迁；Notebook 只保留明确非运行档案 |
| 6 | complete | Activity/Audit/Architecture/Infra 迁移；Infra typed graph 与 5/5/39 声明校验通过 |
| 7 | complete | Cockpit read model、显式 REST route 和 199 Tool policy/contract coverage 已落地 |
| 8 | complete | 旧代码入口、兼容 package、失效 Team assets 已删除；仅保留含二进制/gitlink 的非运行档案 |
| 9 | complete | 64/64 OC App、Contexture 199 Tool、架构/合同/ADR、Panel/Web build、真实 Kanboard Gate-4/Gate-5 全绿 |

本表只在证据存在时更新，不能以“代码已写但未验证”标记完成。
