---
doc: plan
title: "Brain、Hands、Resident Hermes 与 Substrate 垂直架构执行方案"
status: implemented
owner: implementation
summary: "以十个独立可回滚迁移波完成 Hands/Substrate 建域、WorkExecution 与 Session authority 分离、Machine 和 Provider 归位、Ops 生成化及 External 退役，并用静态、契约、数据和 live golden journey 四层 Gate 控制切流。"
source_spec: hands-substrate-vertical-architecture-detailed-design
last_updated: "2026-08-29"
baseline: "a024cf30"
adr_refs: ["0124"]
---

# Brain、Hands、Resident Hermes 与 Substrate 垂直架构执行方案

> **状态：已实施。** 目标边界以
> [`hands-substrate-vertical-architecture-detailed-design.md`](hands-substrate-vertical-architecture-detailed-design.md)
> 为准。本文保留施工顺序、数据迁移、Gate 和回滚作为实施记录。W0—W10 已完成；Omnigent 的真实账号、
> Host、浏览器及灾备 live gate 仍由独立 evidence matrix 管理，不与架构迁移完成状态混淆。
>
> 基线：`master@a024cf30`，工作树在起草前干净。实际开工时必须重新记录 SHA、数据库备份标识、环境和
> enabled flags，不能把本文基线当作未来现场事实。

## 实施收口（2026-08-29）

| 波次 | 结果 | 主要落点 |
|---|---|---|
| W0 | 完成 | `owners.yaml`、runtime descriptor schema、vertical ownership gate |
| W1 | 完成 | 多 Session ordering 归 `oc_app/modules/execution` |
| W2–W4 | 完成 | `hands/control`、`HandsRole`、ExecutionGrant 拆分、Hands/Execution 新表与可回滚迁移器 |
| W5 | 完成 | Runner physical/lifecycle owner 迁至 `hands/runner`，发布包已重建 |
| W6 | 完成 | Hermes jobs、API client 与运维入口归 `hermes/` |
| W7 | 完成 | Machine catalog 迁至 `substrate/machines`，OC App 只保留 Infrastructure facade |
| W8 | 完成 | 第三方组件按 product/provider/Substrate 归位，顶层 `external/` 删除 |
| W9 | 完成 | owner-local compose fragments + `ops/environments/core.yaml` 确定性生成部署投影 |
| W10 | 完成 | 旧 Runtime route/ref/config、`infra://`、顶层 `runner/` 与手写兼容 owner 清理 |

最终验收命令为 `PYTHONPATH=. .venv/bin/python tools/verification/agent_interface_gate.py offline`；
生成部署另以 `ops/generate_runtime.py --check` 和 `docker compose config --quiet` 校验。

---

## 0. 交付结果

全部完成后：

- 顶层 `hands/` 拥有 Hands Control、Omnigent Provider、Runner 与远程现场能力。
- 顶层 `substrate/` 拥有 Machine catalog 和经准入的共享技术能力。
- `oc_app` 只保留 Hands/Infrastructure 的稳定 facade 与 Brain 业务 authority。
- WorkExecution 拥有多 Session 的业务顺序、HITL、结果与验收；Hands 只管理执行资源。
- `hermes/` 拥有 Resident runtime、system jobs、Studio、build、patch 和专属运维合同。
- owner-local runtime descriptors 可确定性生成部署栈和 Operations projection。
- `external/`、旧 `runtime/*` 兼容接口、`OC_RUNTIME_*` 兼容键和 `infra://` URI 全部在有证据后退役。
- Workbench 直连、Prefect、Kanboard 和 Resident Hermes 的既有运行链路无回归。

## 1. 施工纪律

### 1.1 七条硬规则

1. **先定 owner，再移动文件。** 每个组件先在 owner matrix 登记 authority、消费者、状态 custody 和恢复
   合同，之后才能迁目录。
2. **接口、数据、进程、部署分波切。** 不在一个提交中同时 rename ref、迁表、拆进程和换 Compose。
3. **单一 authority，不做无期限双写。** 数据迁移采用 backup → copy → verify → cutover → old read-only；
   只有有界、可证明的过渡才允许 dual-write。
4. **兼容层只有读入/路由兼容。** 新旧入口必须调用同一 Application；禁止复制两套状态机。
5. **未知保持未知。** Provider 不可达时不得回退陈旧 Activity 数据冒充 live state。
6. **真实 Gate 决定切流。** mock、unit test、容器 healthy 不能替代真实 Host、真实账号和恢复演练。
7. **每波同 PR 更新现状设计。** 只有已落地且验收的部分才能进入 `docs/design/`。

### 1.2 不得合并的变更

以下任意两项原则上不得压进同一不可回滚提交：

- Contexture namespace rename。
- HTTP/Machine API route rename。
- SQLite table migration。
- Python package physical move。
- Runner service/package physical move。
- Provider image/config cutover。
- Compose generator 切换。
- 删除 legacy compatibility。

### 1.3 每波标准证据包

```text
.gen/evidence/vertical-slicing/<wave>/
  baseline.json           git SHA、environment、flags、schema versions
  static-gates.json       dependency/layout/result-shape gates
  migration-receipt.json  copy/count/hash/cutover/rollback 数据
  live-receipts/          真实链路脱敏收据
  rollback-check.md       回滚演练结果
```

若仓库现有 evidence catalog 对路径有其他要求，以 catalog 为准，但内容闭集不变。

## 2. 当前基线与已知切点

| 当前切点 | 当前 owner/位置 | 目标 |
|---|---|---|
| `RuntimeRole` | `oc_app/capabilities/runtime/role.py` | `HandsRole` facade |
| Session domain/application | `oc_app/modules/runtime_session` | `hands/control` |
| multi-Session orchestration | `runtime_session` | `oc_app/modules/execution` |
| AgentSpec | `runtime_session/adapters/agent_spec.py` | Brain grant compiler + Hands materializer |
| runtime tables | `oc_app/platform/persistence/object_db.py` | Hands store + Execution store |
| Omnigent assets | `external/execution/omnigent`、`ops/deploy/omnigent-*` | `hands/providers/omnigent` |
| Runner | 顶层 `runner/` | `hands/runner/` |
| Machine catalog | `oc_app/modules/infra` | `substrate/machines` |
| deployed units | `oc_app/modules/operations/.../deployed_units.yaml` | owner descriptors 生成的 Operations projection |
| Hermes jobs | `ops/schedules/hermes` | `hermes/scheduling/system_jobs` |
| Hermes connectors | `oc_app/platform/connectors/hermes_*` | consumer adapter 或 `hermes/api` |
| 第三方组件 | `external/*` | owner-local provider 或 Substrate domain |
| 全栈装配 | `ops/compose/stack.yml` | owner fragments + environment selection 生成 |

## 3. 迁移波总览

| 波次 | 目标 | 是否改变 live authority | 主要回滚 |
|---|---|---:|---|
| W0 | 决策、owner matrix、负向架构闸 | 否 | 停用/修正 gates；决策由新 ADR 演化 |
| W1 | orchestration 回 WorkExecution | 否，先复用旧表 | route/ref alias 回切 |
| W2 | 建 `hands/`、HandsAPI 与进程内装配 | 否 | bootstrap 切回 RuntimeApplication |
| W3 | `runtime/*` → `hands/*` 产品接口迁移 | 否 | 兼容 route/ref |
| W4 | Hands/Execution 数据 authority cutover | 是 | 旧表只读回切 |
| W5 | Runner lifecycle/physical owner 归 Hands | 是，进程包路径变化 | 使用旧 artifact/service |
| W6 | Resident Hermes 资产垂直归位 | 是，schedule/build 路径变化 | 旧 descriptor/reconcile 回切 |
| W7 | Machine 与 Substrate 建域 | 是，Machine repository owner 变化 | MachineCatalog adapter 回切 |
| W8 | feature Provider 与共享能力归位，退役 External | 部分 | 单组件回切 owner descriptor |
| W9 | Ops 生成化与 Operations projection 切换 | 是，装配 source 变化 | 使用最后一份手写 stack |
| W10 | 删除兼容层、旧表、旧目录并最终验收 | 是，不可轻率回滚 | 发布级 rollback + backup |

W0—W3 可以在不改变生产 authority 的情况下连续推进；W4 以后每波都需要独立维护窗口。

## 4. W0：固定 owner、合同与门禁

### 4.1 改动

- 接受 ADR 0125，并把 ADR 0122 标为 superseded。
- 建立机器可读 owner matrix，至少覆盖现有 16 类组件及 compose-only units。
- 定义 runtime descriptor schema，但不立刻迁现有 manifest。
- 为 HandsAPI、MachineCatalogPort、ExecutionGrant 建立 provider-neutral contract skeleton。
- 更新 architecture contract vocabulary：Brain、Hands、Resident Hermes、Substrate、Operations、Ops。
- 增加负向 dependency/layout gate。

建议文件：

```text
tools/architecture/contracts/system/owners.yaml
tools/architecture/contracts/system/runtime-descriptor.schema.json
tools/architecture/check_vertical_ownership.py
```

### 4.2 owner matrix 最小字段

```yaml
- component: omnigent
  lifecycle_owner: hands/providers/omnigent
  authority: hands-session-live-state
  consumers: [hands, cockpit-workbench]
  state_custody: [omnigent-database, omnigent-artifacts]
  current_paths: [external/execution/omnigent, ops/deploy/omnigent-up.sh]
  target_paths: [hands/providers/omnigent]
  migration_wave: W2
```

### 4.3 Gate

- 每个 `external/catalog.yaml` 条目恰有一个目标 owner。
- compose 中每个服务恰有一个 lifecycle owner；环境 bridge 可以标 `ops/environment-wiring`，但不能用它
  掩盖应用 owner。
- owner ref 指向登记过的 bounded context，不从目录名自动派生。
- 新 gate 在当前基线上可以通过 grandfathered allow-list；新增违规必须失败。

### 4.4 回滚

W0 不改变 runtime。回滚只删除新 contract/gate；ADR 只在发现根本性设计错误时由新 ADR 取代，不通过
代码 revert 假装决策不存在。

## 5. W1：先把业务 orchestration 抽回 WorkExecution

这是最低风险且最能暴露错误 authority 的第一刀。

### 5.1 迁移内容

从 `oc_app/modules/runtime_session` 移出：

- `RuntimeOrchestrationStep`。
- `RuntimeSessionOrchestration`。
- create/get/list/append/close/usage orchestration use cases。
- orchestration repository protocol 和 Object DB adapter 方法。

迁入现有：

```text
oc_app/modules/execution/domain/orchestration.py
oc_app/modules/execution/application/orchestration.py
oc_app/modules/execution/adapters/orchestration_repository.py
```

`ExecutionAPI` 增加 orchestration contract；`WorkExecutionRole` 增加对应 tools。

### 5.2 首轮不做的事

- 不改 `runtime_session_orchestration` 旧表名。
- 不改现有 `rto_` ID。
- 不移动 Session binding/intent/Host link。
- 不切换 Runner 默认 provider。

### 5.3 兼容接口

新增 canonical：

```text
work-execution/create-orchestration
work-execution/get-orchestration
work-execution/list-orchestrations
work-execution/append-orchestration-step
work-execution/close-orchestration
work-execution/orchestration-usage
```

Runner Machine API 新增 `/v1/runner/execution/orchestrations*`。旧 runtime route 作为 thin alias，一个发布周期
内调用同一 `ExecutionApplication`。

### 5.4 测试

- 纯 domain：步骤状态、developer/reviewer/fixer 顺序、CAS、idempotent close。
- authority：runtime_session package 不再出现 WorkItem acceptance/orchestration 类型。
- compatibility：旧新 route 对同一 fixture 返回逐字段一致结果。
- Prefect kill/restart：旧 checkpoint 中 `rto_` ref 可继续恢复。

### 5.5 回滚

保留旧 route；如新 Execution wiring 失败，bootstrap 可切回旧 service wrapper。因为表与 ID 未变，无数据
回滚。

## 6. W2：建立 Hands Plane 与进程内 HandsAPI

### 6.1 新建 owner package

```text
hands/control/api/
hands/control/domain/
hands/control/application/
hands/control/persistence/
hands/control/adapters/
hands/providers/omnigent/
```

迁移除 orchestration 外的 runtime_session 代码。迁移时先复制到新 package、建立 import direction gate，
再删除旧实现；不允许长期维护两份 domain model。

### 6.2 HandsAPI 冻结

至少包含：

```python
class HandsAPI(Protocol):
    def capabilities(self, actor, scope) -> dict: ...
    def hosts(self, actor, query) -> dict: ...
    def host(self, actor, ref) -> dict: ...
    def harnesses(self, actor, query) -> dict: ...
    def sessions(self, actor, query) -> dict: ...
    def session(self, actor, ref) -> dict: ...
    def allocations(self, actor, query) -> dict: ...
    def bindings(self, actor, query) -> dict: ...
    def binding(self, actor, ref) -> dict: ...
    def allocate_session(self, actor, request, idempotency_key) -> dict: ...
    def adopt_session(self, actor, command) -> dict: ...
    def release_binding(self, actor, ref, expected_revision) -> dict: ...
    def interrupt_session(self, actor, ref, expected_revision) -> dict: ...
    def archive_session(self, actor, ref, expected_revision) -> dict: ...
    def delete_session(self, actor, ref, expected_revision) -> dict: ...
    def host_links(self, actor, query) -> dict: ...
    def link_host(self, actor, command) -> dict: ...
    def reconcile_intents(self, actor, query) -> dict: ...
    def reconcile_bindings(self, actor, query) -> dict: ...
```

具体 Python signature 可以按现有 facade 风格调整，但语义闭集、actor/scope、idempotency、CAS 和
availability 字段不得丢失。

### 6.3 进程内装配

`oc_app/bootstrap/services.py` 暂时实例化本地 `HandsApplication`，并通过 `channels.hands_api` 注入
`HandsRole`。OC 业务模块只能看到 Protocol；只有 bootstrap 可以 import `hands.control.adapters`。

这一步不引入新端口、服务发现和网络故障模式。未来若拆成独立进程，替换的是 bootstrap binding，不是
业务 contract。

### 6.4 AgentSpec 拆分

- 在 `oc_app/modules/execution` 增加 `ExecutionGrantCompiler`。
- 在 `hands/providers/omnigent` 增加 AgentSpec materializer。
- 通过 contract fixture 确认相同业务 policy 生成的 effective provider ceiling 不扩大。
- WorkItem lookup 从 Hands 完全移除；Hands 只接收 grant 和稳定 refs。

### 6.5 Gate

- `hands/` 不 import `oc_app.modules`、`oc_app.capabilities`。
- `oc_app/modules` 不 import `hands`；bootstrap allow-list 除外。
- Provider DTO 不能穿过 `HandsAPI`。
- 旧 RuntimeApplication contract tests 在新 HandsApplication 上重放通过。
- managed create 仍由现有 feature flag 控制，默认状态不因搬迁改变。

### 6.6 回滚

保留旧 bootstrap factory 一个版本，但它应调用同一迁移后的 domain/application，不复制代码。回滚只切
factory binding，不改表和 Provider。

## 7. W3：产品表面从 Runtime 收敛为 Hands

### 7.1 Contexture

- 新增 `oc_app/capabilities/hands/role.py`。
- 编译根使用 `HandsRole`，删除可发现的 `RuntimeRole`。
- `runtime/*orchestration*` 已在 W1 进入 `work-execution/*`。
- 若 Contexture alias 会暴露第二棵 Role，则不做 Role alias；一次性更新所有生成清单和安装包。

### 7.2 HTTP、Runner 与配置

- Human/Runner route 增加 `/hands/*` canonical。
- `runner/oc_runner/runtime_client.py` 改为 `hands_client.py`。
- `runner/oc_runner/runtime_orchestration.py` 改为 `execution_orchestration.py`。
- `OC_HANDS_*` 成为 canonical，读取 `OC_RUNTIME_*` fallback。
- runner YAML 使用 `hands:`，兼容读取 `runtime:`。

### 7.3 兼容纪律

兼容层必须记录：

```text
legacy_name
canonical_name
introduced_release
remove_after_release
caller_count metric
owner
```

新旧配置同时存在且不一致时启动失败。旧 route 的响应头或 receipt 带 deprecation 信息；不得改变 payload
shape 破坏旧 Runner。

### 7.4 Gate

- Contexture wire baseline 只公开 `hands/*` canonical。
- Runner release manifest 不包含旧 Tool ref。
- HTTP compatibility test 覆盖旧新 route。
- E2E：interactive read、managed create disabled path、Host link authorization 都通过。

### 7.5 回滚

恢复旧 wire baseline 和 RuntimeRole 编译即可；此时底层仍是同一 HandsApplication，无数据差异。

## 8. W4：数据 authority cutover

### 8.1 目标迁移

| 当前表 | 目标表/owner |
|---|---|
| `runtime_session_intent` | `hand_session_intent` / Hands |
| `runtime_session_binding` | `hand_session_binding` / Hands |
| `runtime_host_link` | `hand_host_link` / Hands |
| `runtime_session_orchestration` | `execution_orchestration` / WorkExecution |

若实现发现 control receipt 当前嵌在 binding document，首轮可保持 document 内结构；不能为了“范式完整”在
同一迁移中引入不必要拆表。

### 8.2 迁移工具要求

迁移工具必须支持：

```text
--plan        输出版本、源目标表、行数和风险，不写
--backup      创建显式备份并返回 backup id
--copy        幂等复制，保留 ID/revision/timestamps
--verify      行数、主键、canonical JSON hash、unique refs、foreign refs
--cutover     写 schema/version receipt，只允许一次
--rollback    仅在旧表仍只读且无新 authority 写入时自动回滚
```

迁移状态不能只存在终端输出，必须落可审计 receipt。

### 8.3 Cutover 顺序

1. 冻结 managed writes；Workbench ad-hoc Session 不受影响。
2. 停 Runner 新 claim，等待或 checkpoint 活跃 flow。
3. 备份 OC Object DB 和 Hands 目标 store。
4. copy 并 verify。
5. 切 Hands repository 与 Execution repository read/write。
6. 旧表改只读或应用层封锁写入。
7. 恢复 Runner，执行 reconcile。
8. 完成一条 canary flow 和一次 rollback rehearsal。

不迁 Omnigent live state、transcript、terminal、files、Prefect checkpoint 或 Kanboard 数据。

### 8.4 双写政策

优先不双写。若因零停机必须双写：

- 只允许在一个明确 release/window 内。
- 旧新写使用同一 idempotency key 和 revision。
- 每笔写同步比较 canonical hash。
- 任一 side 失败即阻止确认成功。
- cutover 后立即停止旧写并保留 divergence report。

### 8.5 回滚边界

在新 store 出现任何新 revision 后，自动回滚不再安全。此时必须反向迁移新 revisions 或从 backup + provider
reconcile 重建，禁止简单把连接字符串指回旧库。

## 9. W5：Runner 归 Hands

### 9.1 先改 owner，后搬目录

第一提交：

- owner matrix、runtime descriptor、docs 将 Runner lifecycle owner 指向 Hands。
- Runner 仅依赖 OC Machine API 与 Hands/Execution contracts。
- Prefect adapter 明确位于 Runner provider seam。

第二提交才移动：

```text
runner/ -> hands/runner/
```

### 9.2 保持兼容的物理标识

一个发布周期内保留：

- Python console/module shim。
- release artifact 名称和 manifest version。
- systemd/Windows service 名称。
- config 查找路径 fallback。
- installer/bootstrap 下载路径。

目录变化不能强迫所有远端机器同一时刻重装。

### 9.3 Gate

- release build reproducible，旧新 artifact 内容映射可解释。
- Prefect kill/restart 后从旧 checkpoint 恢复。
- 真 Card：claim → Hands allocate → Omnigent → outcome → Execution complete。
- HITL suspend/resume。
- Runner 升级失败时使用上一 artifact 能继续工作。

### 9.4 回滚

Distribution 保留上一版 artifact 和 service descriptor；回滚 Runner 不回滚 Hands store。因为 API 已在 W3
兼容，旧 Runner 仍可经 legacy route 调用新 Application。

## 10. W6：Resident Hermes 垂直归位

### 10.1 文件迁移

```text
ops/schedules/hermes/
  -> hermes/scheduling/system_jobs/

compose inline hermes-studio build
  -> hermes/surfaces/studio/

Hermes-specific deploy/backup/probe
  -> hermes/operations/
```

Ops environment 只选择启用的 system jobs，并调用 Hermes reconciler。

### 10.2 Connector 归位

- Schedule adapter 只知道 schedule wire contract。
- AgentRun/maintenance adapter 只知道 run/cron maintenance contract。
- Team usage adapter 只知道 provider metadata contract。
- Lark notification 进入实际 Team/learning consumer。
- 共享 DTO 仅在重复真实出现时抽为 `hermes/api` typed client。

删除 `oc_app/platform/connectors` 的 Provider 桶前，逐一证明所有调用点已迁。

### 10.3 Gate

- system jobs descriptor 从 Hermes owner 路径装配到 core 环境。
- reconcile dry-run 与 apply 幂等。
- Action Chat 使用同一 Resident identity。
- 真实 IM 往返。
- Schedule list/create/run-now/status。
- backup/restore 后 Home identity、cron 与 conversation continuity 不变。
- 普通 Omnigent Hermes Session 不出现在 Resident identity projection 中。

### 10.4 回滚

Ops 在一个版本内接受旧、新 system jobs descriptor location，但 canonical 只写新路径。恢复旧部署时不复制
Home，只切 descriptor source 和 image pin。

## 11. W7：Machine authority 与 Substrate 建域

### 11.1 Machine 迁移

从 `oc_app/modules/infra` 迁移：

- `Machine` domain model。
- `machines.yaml` 与 schema。
- `MachineDeclarationRepository`。
- 静态 validation。

到：

```text
substrate/machines/domain/
substrate/machines/declarations/
substrate/machines/api/
substrate/machines/validation/
```

`machine://` URI 和机器名称不变。

### 11.2 OC facade

OC App 保留 Infrastructure/Machines capability 与 `MachineCatalogPort` adapter，不再解析 YAML。旧
`infra/machines/*` 路由兼容一个发布周期；新的 canonical 名由接口评审在 W7 开始前冻结，推荐：

```text
infrastructure/machines/list
infrastructure/machines/get
```

`infra/assurance/validate` 拆为：

- Substrate declaration validation。
- Ops live observe。
- Operations deployment consistency。

### 11.3 Host/Machine link

Hands 保存显式 `provider_host_ref ↔ machine://`。Machine catalog 不保存 Host live state；Hands 不修改
Machine declaration。link 需验证：

- Machine ref 存在。
- Provider Host proof 对应当前 actor/machine credential。
- platform/trust constraints 不冲突。
- 同一 Host/Machine 唯一性与 CAS。

### 11.4 第一批 Substrate owner

以下值是逻辑 `owner_ref`；对应 Python/文件路径中的复合 segment 使用下划线：

- `docker-daemon`: `substrate/compute/container-runtime`。
- `nginx`: 先按 consumer 审计；共享 ingress 才归 `substrate/connectivity/ingress`。
- `derper`: `substrate/connectivity/derp`。
- `cli-proxy-api`: `substrate/inference/router`。
- `otel-ingest`: `substrate/observability/telemetry-ingest`。
- `agentgateway`: `substrate/tool-access/gateway`。

### 11.5 Gate 与回滚

- Machine YAML old/new repository differential read 完全一致。
- Hands placement、Ops doctor、Cockpit Infra view 都经 Port 读取。
- 无消费者直接解析 Machine YAML。
- 回滚时将 MachineCatalog adapter 指回旧 repository；URI 与内容未变，无数据迁移。

## 12. W8：Provider 归位与 External 退役

### 12.1 逐组件迁移模板

每个组件独立提交并执行：

1. 在目标 owner 创建 provider/runtime descriptor。
2. 搬 source lock、Dockerfile、config template、health、backup/restore。
3. 更新 consumer adapter 和 Ops environment selection。
4. 运行 component contract + live smoke。
5. 删除旧路径并增加禁止回流 gate。
6. 更新 owner matrix 状态为 migrated。

### 12.2 推荐顺序

按依赖与风险从低到高：

1. Content Ingress：LangBot、RSSHub、ChubbySkills。
2. WorkPlan/Kanboard、Notebook/SilverBullet。
3. telemetry、DERP、inference router。
4. tool access gateway、Lark、Playwright。
5. Omnigent source/deploy assets 和 Happy/bridges。
6. Prefect runtime descriptor。
7. n8n 最后裁决：有真实 owner/contract 才迁；否则进入 experimental/roadmap 并不参与 core stack。

### 12.3 External 删除 Gate

- `external/catalog.yaml` 所有条目状态为 migrated/retired。
- 仓内没有 runtime 对旧路径的 import、volume、Dockerfile context、docs current anchor。
- Operations projection owner refs 不再出现 `external/`。
- `external/` 只剩迁移说明时，直接删除整个目录；历史由 Git 保留。

### 12.4 回滚

每个组件可通过上一个 owner descriptor/image digest 单独回滚。不要为了目录回滚复制两份 state volume；
物理 state custody 保持不变，切换的是 build/config source。

## 13. W9：Ops 生成化

### 13.1 Environment selection

`units` 使用逻辑 owner unit id，不是 Python import path：

```yaml
schema_version: 1
environment: core
machines:
  - machine://core-host
units:
  - hands/providers/omnigent/server
  - hands/runner/prefect
  - hermes/instances/conversation
  - hermes/scheduling/system-jobs
  - substrate/tool-access/gateway
  - substrate/inference/router
  - oc-app
```

环境文件只选择 unit 和 environment-specific binding，不复制 image pin、health contract 或 recovery procedure。

### 13.2 Generator

输入：owner descriptors、environment selection、secret refs、Machine catalog。

输出：

- deterministic Compose/host-task fragments。
- Operations Deployed Unit projection。
- Expectations/probe plan。
- secret reference manifest，不含 value。
- content digest 和 provenance。

同一输入必须产生字节稳定输出。生成器先支持 `--check`，之后才接管 apply。

### 13.3 切换步骤

1. 对当前手写 `ops/compose/stack.yml` 生成等价 shadow stack。
2. 规范化后 diff image、ports、volumes、networks、health、depends_on、secrets。
3. 在隔离 project name 启动 shadow stack 做 smoke。
4. backup 并保存当前 compose/config receipts。
5. 生产 apply 使用生成 stack。
6. 观察一个完整发布周期。
7. 将手写 stack 收为薄入口或删除。

### 13.4 `infra://` URI 迁移

Operations projection 同时接受旧 `infra://` 读入并输出 canonical `deployed-unit://`。迁移所有 expectations、
Cockpit fixtures、tests 和 docs 后，统计旧 URI 零调用，再移除 parser fallback。

### 13.5 回滚

保留最后一份已验证手写 stack、resolved env 和 image digest。回滚只允许使用保存的明确文件，不允许运行
旧 generator 重新生成“看起来一样”的结果。

## 14. W10：删除兼容层与最终收口

只有满足以下前置才能开始：

- 至少一个完整发布周期无 legacy caller。
- 三条 live golden journey 全绿。
- W4 数据 rollback rehearsal 已完成。
- owner matrix 无 pending core component。
- generated stack 已完成一次升级和一次恢复演练。

删除：

- `runtime/*` refs 和 `/v1/runner/runtime/*` routes。
- `OC_RUNTIME_*` fallback 和 runner `runtime:` 配置。
- old RuntimeRole/import shims。
- old runtime tables，按备份保留政策执行。
- `infra://` parser fallback。
- 顶层 `runner/` compatibility shims。
- `external/`。
- provider-specific Ops scripts 和手写重复 catalog。

同一波更新所有 `docs/design/`、glossary、wire baseline、release manifests、E2E 和操作 runbook，并重新生成
索引。

## 15. API 与数据迁移检查表

### 15.1 API result shape

每一条旧新接口需生成 machine-readable diff：

- 字段名与类型。
- required/optional。
- availability/freshness 语义。
- ref scheme。
- authorization error。
- idempotency/CAS error。
- unsupported Provider capability。

兼容层允许 ref namespace 和 deprecation metadata 不同，核心 payload 不得意外变化。

### 15.2 数据验证

```text
row_count(source) == row_count(target)
primary_keys(source) == primary_keys(target)
canonical_hash(source_document) == canonical_hash(target_document)
no_duplicate_provider_ref
all_business_refs syntactically valid
all_machine_refs resolve
all_orchestration hand_binding_refs resolve or registered legacy-gap
migration rerun is idempotent
```

允许的 legacy gap 必须逐条登记 owner、原因和处理波次，不能用“skip invalid”吞掉。

## 16. 验证矩阵

### 16.1 静态层

- dependency/import gates。
- provider-name placement gate。
- owner matrix completeness。
- runtime descriptor schema。
- Contexture capability/wire baseline。
- route registry。
- environment/config schema。
- generated artifact freshness。

### 16.2 组件层

- Hands domain/application/repository。
- Omnigent anti-corruption adapter。
- ExecutionGrant compiler 与 AgentSpec materializer。
- WorkExecution orchestration。
- MachineCatalog Port。
- Operations projection generator。
- owner-local backup/restore validators。

### 16.3 集成层

- OC bootstrap → in-process HandsAPI。
- Runner → Machine API → Hands → Omnigent。
- WorkExecution → Runner/Prefect checkpoint。
- Hands Host link → Machine catalog。
- Ops generator → compose → Operations projection。
- Hermes system jobs → Provider Home reconcile。

### 16.4 Live golden journeys

**GJ-1 交互 Hand**

1. 官方 Host 连接 Omnigent。
2. 用户从 Workbench 建 Session。
3. Session 中 Agent 经 OC MCP 读取 scoped Project 并完成一次允许的业务写。
4. Browser network 证明 chat/terminal/files 不经过 OC App。

**GJ-2 自动 Runner**

1. Runner claim 真 Card。
2. Prefect 创建 flow/checkpoint。
3. WorkExecution 产生 grant；Hands allocate/create Session。
4. kill Runner/worker/Provider 各一次并恢复。
5. HITL 一次。
6. outcome/evidence 回 WorkExecution，由业务 acceptance 收口。

**GJ-3 Resident Hermes**

1. Cockpit Action Chat 使用唯一 Resident identity。
2. 真实 IM 收发一次。
3. Schedule list/create/run-now/status。
4. system job reconcile 幂等。
5. Home backup/restore 后 identity 和 continuity 收据一致。

## 17. 风险与缓解

| 风险 | 发生信号 | 缓解 |
|---|---|---|
| Hands 变成第二 Brain | Hands 开始读取 WorkItem/Team repository | import gate + ExecutionRequest/Grant contract |
| Substrate 变成新 common | 单 consumer 组件或通用 utils 进入 | 双消费者准入 + 禁止 common/shared/base |
| Ops 仍是实现 owner | Provider source pin/backup 继续只在 ops | descriptor completeness gate |
| 同时存在两套 binding truth | old/new 表都在写且 hash 漂移 | bounded migration + cutover receipt |
| ref rename 破坏远端 Runner | legacy route 调用上升或 404 | 一个发布周期 alias + artifact 回滚 |
| Resident Hermes 被普通 Session 替代 | Home/identity/cron 不一致 | GJ-3 硬 Gate，默认不 attach |
| Machine 与 Host 再次混淆 | live capacity 写入 Machine YAML | Machine schema + Host link contract |
| generated compose 漂移 | 同输入输出不同或缺 unit | deterministic generator + normalized diff |
| 外部组件被错误晋级 Substrate | 只有一个真实 consumer | owner matrix consumer evidence review |
| 文档先于实现成为假现状 | docs/design 写目标态 | 每波落地后才更新 current design |

## 18. 推荐提交序列

一次提交应小于一个迁移波，推荐至少以下序列：

```text
01 docs(architecture): accept vertical ownership and owner matrix
02 test(architecture): add vertical ownership negative gates
03 refactor(execution): own multi-session orchestration
04 feat(hands): introduce provider-neutral HandsAPI and domain
05 refactor(hands): move Omnigent adapter and split AgentSpec compilation
06 refactor(capabilities): expose hands namespace with compatibility routes
07 migrate(data): copy and cut over Hands/Execution state
08 refactor(runner): make Hands the lifecycle owner
09 refactor(runner): move package with release compatibility
10 refactor(hermes): own system jobs, surfaces and provider operations
11 refactor(substrate): own Machine catalog and shared compute/connectivity
12 refactor(providers): rehome WorkPlan/Notebook/ContentIngress providers
13 refactor(substrate): rehome inference/tool-access/telemetry providers
14 refactor(ops): generate stack and deployed-unit projection
15 refactor(external): retire external catalog and directory
16 cleanup(compat): remove runtime/infra legacy aliases after evidence
17 docs(design): reconcile final current architecture and runbooks
```

数据迁移提交必须只包含 migration、repository cutover、tests 和对应 docs；不能顺便做目录美化。

## 19. 每波交付模板

实现者在每波完成时填写：

```markdown
### Wn completion

- baseline:
- commits:
- owner changes:
- contract changes:
- data migration receipt:
- static gates:
- component gates:
- live gates:
- compatibility retained:
- rollback tested:
- docs/design updated:
- remaining risks:
- decision: hold | canary | production | rollback
```

没有 `rollback tested` 和 `decision` 的波次不能自动进入下一波。

## 20. Definition of Done

程序级完成必须同时具备：

- ADR 0125 的所有责任边界已成为代码和数据事实。
- 目标目录、API、owner matrix、runtime descriptors 和 generated deployment 一致。
- 所有 legacy alias 有零调用证据并删除。
- 所有数据库迁移有 backup、hash verify、cutover 和 rollback receipt。
- 三条 live golden journey 使用真实 Provider、真实身份和真实恢复场景通过。
- architecture、agent interface、release freshness、docs lifecycle、E2E 全绿。
- `docs/design/` 已按最终代码更新，不再把 Runtime authority 写在 OC App，也不再把 External/Infra 当 owner。
- `docs/TODO.md` 只保留明确延期项，不保留“迁移以后再看”的无 owner 尾巴。

任何一项未满足，状态只能是“阶段落地”或“canary”，不能称为垂直架构重构完成。
