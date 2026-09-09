# Omnigent × OC：统一 Agent 运行平面落地执行计划

> 状态：实施中（M0—M9 已形成默认关闭的可运行竖切；真实多 Host/生产身份 Gate 尚未放行）。目标架构见
> [`omnigent-runtime-plane-detailed-design.md`](omnigent-runtime-plane-detailed-design.md)。
>
> 写给谁：可以按阶段接力的实现者。阶段内可以拆小提交，但不得跳过 Gate；遇到与目标设计冲突的
> Provider 现实，先记录证据并回到架构裁定，不在 Adapter 中暗自重造机制。
>
> 基线：OC `master@850d9a71`；Omnigent 固定 `8ad8c7bd7`。本计划不授权直接替换生产 Runner 或
> Resident Hermes。逐 Gate 的 fail-closed 账本见
> [`omnigent-runtime-plane-gates.json`](../evidence/omnigent-runtime-plane-gates.json)；尚需真实账号、Host、生产身份和
> 恢复窗口的独立执行手册见
> [`omnigent-runtime-plane-remaining-work.md`](omnigent-runtime-plane-remaining-work.md)。

---

## 当前执行状态（2026-08-29）

“代码已形成”与“生产 Gate 已放行”是两件事；下表以前者说明本分支实际落点，以后者约束任何切流：

| 阶段 | 已形成的可执行产物 | 尚未放行的 Gate |
|---|---|---|
| M0 | 固定源码/镜像、完整能力矩阵、可重复的一次性 Server+官方 Host WebSocket canary、ACL 组件合同 | 双真实 Host、三种真实 Hand、公网双账户与移动完整操作 |
| M1 | loopback Compose、独立存储、backup/restore/无损 rehearsal、专用 ingress 模板 | 生产身份链、异地副本、真实 destructive restore 窗口 |
| M2 | `oc omnigent` 全生命周期、安装与 activation 双重 Node 22+ 预检、脱敏 status、真实 locked-source 安装 receipt | 登录后的双机 service/reconnect/repair |
| M3 | Cockpit 一级 Workbench、PC/手机 iframe、独立打开、`?v=runtime&session=` 直达上游 `/c/:id`；本地 122 项 Playwright 全绿 | 真实 origin/cookie/CSP、390px terminal/files/diff/approval、双账户 E2E |
| M4 | Provider health/Host/Harness/Session 有界读取、分页与严格 DTO 清洗 | 生产 workload 身份与大 inventory 性能证据 |
| M5 | Runtime Role、binding/link/control/reconcile、CAS/send fence、authoritative session-scoped AgentSpec | 真实生产 identity/ACL 与大 inventory 恢复证据 |
| M6 | Runtime Activity projection、Host link 与 placement 迁移 dry-run/apply/rollback 工具 | linked Host allow-list 的真实 shadow 对比与停止旧写链 |
| M7 | Prefect 可选 Omnigent driver、OAuth refresh、snapshot/SSE、循环 multi-HITL；Gate-2 已实测 kill/restart 后无重放恢复 | 真 Card + 真 Codex/Claude Code 的完整故障矩阵 |
| M8 | 已形成 mixed-lane、heartbeat 真相隔离、原子 Session+专属 Agent、双重 attestation、直连 Host launch/events 与首消息 crash fence；固定镜像 HTTP 组件测试已证明 bundled create；`server --agent` 降为人工 template/兼容链 | 三种真实 Harness journey、观察期与旧 lane 零调用证据；尚未删 legacy |
| M9 | `RuntimeSessionOrchestration` digest-only ledger、CAS/idempotent close、developer→reviewer→fixer 独立 Session 协调器、reviewer sandbox 只读收窄、Prefect checkpoint 恢复、live Provider usage 聚合及可恢复 archive-release retention 已形成；定向 kill/restart 测试和生产 `card_flow` kill-resume Gate 全绿 | 三种真实 Harness 的多 Session journey、真实 Provider retention/usage 演练与生产观察期；默认关闭，不得越过 M8 live Gate |
| M10 | 已完成固定源码可行性审计；现有 `bind-session` 可关联普通人工 Session，但不把它冒充 Resident 投影 | 固定上游无“附着现有 Hermes 进程/Home”的公开 seam，`hermes-native` 会新建 runner-owned tmux 和 per-Session `HERMES_HOME`；因此 observer/controller 未启用，等待上游/Resident bridge 与 GJ03 证明 |

因此当前默认仍是 `OC_RUNTIME_MANAGED_CREATE=disabled`、旧 Runner lane 保留；不能把已通过的组件测试写成
生产切流完成。后续执行只应沿每个 Gate 补真实证据，不再扩散第二套控制面。

---

## 0. 交付结果

全部阶段完成后，用户得到以下系统：

1. OC bootstrap/CLI 可在各 OS account 安装、登录、pair、运维官方 Omnigent Host；Host 直连 Server。
2. Cockpit PC/手机有完整 Workbench，iframe 中的浏览器直连 Omnigent 独立 origin，不经过 Cockpit
   Gateway/Panel 或 OC App。
3. OC App 有一级 Runtime Role，可以读 Host/Harness/Session inventory，并为自动化创建和管理 Session。
4. OC 只持 `ManagedSessionBinding` 和 `RuntimeHostLink`；Session live truth、terminal/files/transcript 留在
   Omnigent。
5. Activity Panorama、Hand 可用性、Agent Host health 从 Omnigent Provider 读取，逐步退役重复探针和
   静态物理能力字段。
6. Prefect Runner 使用 Runtime Role 创建 Omnigent Session，保留 claim、flow、HITL、Card 回报和 WorkItem
   验收边界。
7. Resident Hermes 的 Home、cron、IM/webhook、Action Chat 和唯一身份无回归。

---

## 1. 施工纪律

### 1.1 五条硬规则

1. **先加后切，按 source 切读，不双写真相。** 新 binding 是新增业务事实；Session state 不复制进 OC。
2. **每阶段可独立回滚。** 旧 ACP/Gateway Runner 在 Omnigent 竖切完全验收前保留，可按 Project placement
   回切。
3. **公开 seam 优先。** 只使用 Omnigent 官方 API/SDK/embed/Agent YAML；禁止读 DB、import 私有模块和
   复制 Web 源码。
4. **未知保持未知。** Provider 不可达时不回落到陈旧缓存冒充在线，也不把缺观测解释成 offline。
5. **首轮不碰 Resident authority。** 任何需要改 Hermes Home/cron/IM 语义的提交移到最后一个可选阶段。

### 1.2 分支与提交边界

推荐一个阶段至少一个可回滚提交，按以下顺序组织：

```text
M0 docs/ADR + upstream lock
M1 deploy + auth + backup
M2 OC CLI / Host package
M3 Cockpit Workbench
M4 Runtime Provider read plane
M5 Runtime Role + binding/control
M6 Activity/Hand/Machine read migration
M7 Runner one-card vertical slice
M8 Runner cutover + legacy cleanup
M9 multi-session orchestration
M10 Resident Hermes optional projection
```

不得把 M3 前端、M5 领域模型和 M7 Runner 切换压在一个不可回滚提交里。

### 1.3 临时开关

在迁移完成前使用显式配置，不用隐式探测决定生产行为：

```text
OC_COCKPIT_WORKBENCH_ENABLED=false
OC_RUNTIME_PROVIDER=disabled|omnigent
OC_RUNTIME_MANAGED_CREATE=disabled|canary|production
OC_RUNTIME_INVENTORY_SOURCE=activity|shadow|omnigent
OC_RUNNER_SESSION_PROVIDER=acp-gateway|omnigent
OC_RUNNER_OMNIGENT_PROJECTS=<closed allow-list>
```

最终收口时删除 `shadow` 和已无用途的 legacy 值；feature flag 不是永久双架构。

---

## 2. 目标代码与部署落点

### 2.1 OC App

```text
oc_app/capabilities/runtime/
  role.py                    RuntimeRole / tools / resources

oc_app/modules/runtime_session/
  domain/
    model.py                 ManagedSessionBinding、RuntimeHostLink、纯校验
    errors.py
  application/
    ports.py                 RuntimeInventoryProvider、RuntimeControlProvider、Repository
    service.py               授权后用例、幂等 create、bind/release/reconcile
  api/
    facade.py
    types.py                 provider-neutral DTO
  adapters/
    objectdb_repository.py
    omnigent.py              仅公开 HTTP/SSE/SDK 反腐层
    agent_spec.py            Team/Policy → versioned Omnigent AgentSpec

oc_app/http_api/runtime_session.py       Cockpit 业务 deep-link/read projection（非 Workbench proxy）
oc_app/machine_api/runtime_session.py    Runner 对同一 Application 的窄投影
```

模块目录使用 `runtime_session`，避免和 Service runtime/`docs/design/40-runtime` 混淆；产品和 Contexture
能力仍叫 Runtime。

### 2.2 Runner

```text
runner/oc_runner/runtime_client.py       调 OC Runtime machine projection
runner/oc_runner/session_execution.py    Provider Session outcome/HITL 归一化
runner/oc_runner/prefect_flow.py          Driver task 改为 Session task（按 flag）
runner/tests/contract/omnigent/           固定 API/event fixtures
runner/tests/integration/                 restart/disconnect/idempotency/live gates
```

`prefect_flow.py` 继续拥有 claim→execute→signal 主流程；不要把 Prefect flow 搬进 Omnigent Adapter。

### 2.3 Cockpit

```text
cockpit/web/src/components/RuntimeWorkbench.tsx  跨 origin iframe host + 独立打开 fallback
cockpit/web/src/nav.ts                   一级 Workbench 入口
cockpit/web/ui-contract/runtime-workbench.spec.ts desktop/mobile/direct-network contract
```

Gateway/Panel 不增加 Omnigent route，也不增加 terminal/chat/file proxy。Project/WorkItem 相关 Session 列表
可经 OC Human HTTP 读取 binding + Provider DTO；完整 Workbench 始终是 Browser → Omnigent origin。

### 2.4 Distribution 与 Operations

```text
distribution/package/omnigent_host/      固定上游 Host artifact 与 service templates
distribution/client/                     `oc omnigent ...` 命令
external/execution/omnigent/             component/authority/version lock
ops/compose/stack.yml                    omnigent-server + DB/artifact/health wiring
ops/                                     backup/restore/upgrade/runbook
```

实际目录若与 component 生成规则不符，以现有 Distribution/External 模式为准，但责任边界不得变化。

---

## 3. 核心合同先冻结

### 3.1 Provider Ports

```python
class RuntimeInventoryProvider(Protocol):
    def capabilities(self) -> RuntimeCapabilities: ...
    def list_hosts(self, scope: RuntimeScope) -> list[RuntimeHostView]: ...
    def get_host(self, ref: str, scope: RuntimeScope) -> RuntimeHostView: ...
    def list_harnesses(self, host_ref: str | None, scope: RuntimeScope) -> list[RuntimeHarnessView]: ...
    def list_sessions(self, query: RuntimeSessionQuery, scope: RuntimeScope) -> list[RuntimeSessionView]: ...
    def get_session(self, ref: str, scope: RuntimeScope) -> RuntimeSessionView: ...

class RuntimeControlProvider(Protocol):
    def create_session(self, intent: RuntimeCreateIntent) -> RuntimeControlReceipt: ...
    def update_session(self, ref: str, changes: RuntimeChanges) -> RuntimeControlReceipt: ...
    def fork_session(self, ref: str, intent: RuntimeForkIntent) -> RuntimeControlReceipt: ...
    def interrupt_session(self, ref: str) -> RuntimeControlReceipt: ...
    def archive_session(self, ref: str) -> RuntimeControlReceipt: ...
    def delete_session(self, ref: str) -> RuntimeControlReceipt: ...
```

Port 不出现 Omnigent Python entity、SQL row、Web UI route 或私有 event class。所有 view 都携带
`provider`、`observed_at`、`availability`；任何缺失 capability 显式返回 unsupported。

### 3.2 Runtime Application 用例

```text
capabilities(actor)
hosts(actor, filters) / host(actor, ref)
harnesses(actor, host_ref)
sessions(actor, filters) / session(actor, ref)
create_session(actor, request, idempotency_key)
update/fork/interrupt/archive/delete_session(actor, binding_or_provider_ref, expected_revision)
bind_session(actor, provider_ref, business_refs, expected_revision)
release_binding(actor, binding_ref, expected_revision)
reconcile(actor_or_worker, binding_ref|batch)
```

MCP、Human HTTP 和 Machine API 都只投影这些用例，不各写一份授权或状态机。Machine API 的增加需要同步
修订“Runner 只有五条路由”的当前 canon/ADR；它仍是显式窄路由，不开放通用 Tool RPC。

### 3.3 持久化结构

`runtime_session_binding` 至少包含：

```text
owner_ref, binding_id, provider, provider_session_ref, origin,
project_ref?, workitem_ref?, card_ref?, role_ref?, conversation_ref?,
executor_kind, placement_json, autonomy, agent_spec_revision, policy_revision,
idempotency_key, relationship, last_control_receipt_json,
revision, created_at, released_at?
```

约束：

- `(owner_ref, binding_id)` 主键；
- `(owner_ref, provider, provider_session_ref)` 唯一；
- `(owner_ref, idempotency_key)` 唯一；
- `relationship` 只能是 `requested|bound|released|gone`；
- 不得增加 `status/last_seen/transcript/workspace_path/terminal` 列。

`runtime_host_link` 只保存动态 Provider Host 与 OC Machine 的映射：

```text
owner_ref, provider, provider_host_ref, machine_ref, paired_by, created_at, revision
```

它不保存 online、capacity、harness 列。若同一 Provider Host 被重新注册，必须显式 repair link，不能按 hostname
猜测 identity。

### 3.4 create 幂等协议

1. 调用方提供稳定 `idempotency_key`，Runner 使用 `runtime:<prefect-flow-run-id>:<card-ref>:<attempt-purpose>`。
2. Runtime Application 原子 reserve Intent；新记录显式为 `dispatch_state=reserved`，旧版缺字段按 `unknown`
   读取，绝不因升级而重发。
3. 每次调用先按 `oc.intent=<digest>` 查 orphan；只有 CAS 赢得 `reserved → dispatching` 的调用能够 POST。
4. Provider 查询在 send fence 前失败时仍可安全重试；fence 后超时/断连进入 `unknown`，只能 reconcile 或
   operator 裁决，不能直接重发 create。
5. Provider ref 已知后，在一个 OC DB transaction 中同时插入/采用 binding、写 Audit receipt、把 Intent
   标为 `bound`；任一步故障整体回滚。
6. Reconciler 收养“有 OC intent tag、无 binding”的 orphan；无 tag 的人工 Session 永不自动收养。

固定上游的 multipart bundled create 会在一个 DB transaction 中创建 Session row、session-scoped Agent、
metadata 与 labels，并返回 `session_id/agent_id`；OC Provider 在返回前再读取原始 Agent bundle。这解决了
pre-start policy 原子性，但网络层仍没有原生 idempotency result。当前 outbox 提供 fail-closed、at-most-one
POST 和按 intent label 收养恢复，不等价于 exactly-once；不得用“请求超时后盲目再建”或 title 猜测。
最小 upstream 合同已固化在
[`../research/omnigent-idempotent-create-contract.md`](../research/omnigent-idempotent-create-contract.md)；只加
header/label filter 不算通过此 Gate。
`OC_RUNTIME_MANAGED_CREATE` 默认 `disabled`。`production` 只有在 WorkItem query、linked Machine platform 与
AgentSpec compiler 三个依赖都已接线时才出现 create capability；缺任一项仍 fail closed。production 的交付
语义是 at-most-once + reconcile，create unknown 需要 operator，不应对外宣传 exactly-once。

### 3.5 AgentSpec 编译

输入只来自已授权的 OC 声明：Role/Profile、executor allow/preference、project/workitem/card refs、autonomy、
policy ceiling、workspace intent 和短期 MCP credential。输出是确定性 bundle，digest 写入 binding。

硬约束：

- prompt 只含稳定业务 ref 和如何调用 OC MCP，不内嵌完整长期上下文；
- credential 是 `runtime-session` kind、project scoped、带 expiry/audience，可独立撤销；
- secret 进入 Omnigent credential/env seam，不进入 transcript；
- Workbench 修改 AgentSpec 不反写 OC Team；
- Mode A Session 不能放宽 Server/OC ceiling。

---

## 4. M0：决策、上游锁定与能力 Spike

### 4.1 产出

- 新 ADR 固化：直连 Workbench、Runtime Role、Provider-backed truth、Prefect/Resident 保留。
- 将 Omnigent commit/image digest、license、SBOM、API/schema/embed build metadata 登记到 external component。
- 独立 dev 部署一台 Server 和至少两台不同 OS/网络条件的 Host。
- 跑 Claude Code、Codex、Hermes 各一条真实 Session，不使用 fake harness 代替最终证明。
- 形成 capability matrix：create idempotency、session tags/metadata、list/get/filter、SSE/WS reconnect、
  approval/clarify、interrupt/fork/archive/delete、worktree、policy/sandbox、ACL、embed。

### 4.2 必做实验

1. Host 在 NAT 后主动连接并重连；Server 重启后 inventory 和 Session 恢复。
2. 同一 native Session 在本地 terminal、浏览器、另一浏览器继续。
3. snapshot 与 live stream 之间制造断线，确认稳定 id/request/event 标识和丢失窗口。
4. create 超时/重复请求，验证是否能可靠找回同一 Session。
5. React 19 宿主加载官方 React 18 embed；若失败，验证隔离 micro-frontend；iframe 保底。
6. 390px 手机 viewport 完成 chat、approval、terminal 输入、文件/diff 查看。
7. 用户尝试放宽 server policy、跨 owner/project 读取 Session、伪造 trusted header。

### 4.3 Gate M0

必须拿到真实证据回答以下问题才进入 M1：

- 三种 Hand 至少能创建、恢复、interrupt；
- API 能支持幂等 create 或已有明确 upstream patch 方案；
- ACL 和 server policy 能在不经过 OC App 时守住边界；
- 已选定 embed / isolated micro-frontend / iframe 中的一条可用路径；
- 已记录 Alpha 上游的已知缺口和固定版本升级方式。

**回滚**：纯研究和文档，无生产流量。

---

## 5. M1：Server、身份、存储与运维基线

### 5.1 部署

- 增加 Omnigent Server 服务；开发可用 SQLite，生产多 Host profile 使用独立 Postgres 或经 M0 证明可接受的
  官方推荐存储。
- artifact 使用官方 local/object store seam，登记 custody、容量、retention、backup 和 restore。
- 生产只跑固定 image digest；禁止容器启动时 pull `latest/main`。
- 健康分开：server live、DB、artifact、Host connected、session runner，不汇总成一个绿色布尔值。

### 5.2 身份

- 优先与 Cockpit 共享 OIDC；建立 `principal://... ↔ Omnigent user id` 显式映射。
- trusted-header 模式只允许 Omnigent 专用 ingress 注入，外缘删除客户端同名 header，并做伪造负测。
- Host 使用 device/OIDC/service credential，独立于 OC Client bearer。
- 建立 operator、普通用户、自动 workload 三类最小角色；默认 deny cross-user session control。

### 5.3 运维

- 写 install/upgrade/backup/restore/credential-rotate/host-repair runbook。
- 做一次空环境恢复：DB + artifact 恢复后，Session metadata、owner/ACL、host link 和历史可读取。
- 上游升级流程固定为 lock 更新 → API/schema/embed diff → contract/live/E2E → canary → production。

### 5.4 Gate M1

- 备份恢复演练通过；
- 未授权 principal/Host/浏览器全部 fail closed；
- OC App、Cockpit、Runner 不挂 Omnigent DB 或 artifact 目录；
- Omnigent 停机不影响 OC App 基本业务读写和 Resident Hermes。

已落地的 fixed-source 证据：隔离真实 Server application + SQL stores 的双用户 list/get/event/stop/archive/
revoke 六项 ACL 合同通过；开发 Server 与 PostgreSQL 以 loopback-only compose profile 持续健康。公网
trusted-header 伪造负测、两个浏览器 accounts 身份和一次真实 DB+artifact destructive restore 仍属于生产
环境 Gate，不以组件测试代替。

**回滚**：停用独立服务并移除 Cockpit Workbench URL；OC 业务数据无迁移。

---

## 6. M2：OC CLI 集成 Omnigent Host

### 6.1 命令与生命周期

实现：

```text
oc omnigent install [--force]
oc omnigent login --server <url>
oc omnigent pair [--server <url>] [--machine machine://<declared-ref>]
oc omnigent start|stop|restart
oc omnigent status [--json] [--sessions]
oc omnigent logs
oc omnigent repair
oc omnigent leave
```

- `install` 复用 Distribution staged render → validate → commit → ledger → rollback。
- `pair` 先用官方 CLI 启动 Host；仅当显式给出 `--machine` 时，才从官方 `host status --json` 取得该
  Server 下唯一 Host id，再用 OC Client 的 client-device credential 调
  `POST /v1/runtime/host-links`。这个窄入口只允许 founder 的 human/client 身份，并再次验证 Host 存在及
  `machine_ref` 已在 OC Infra 声明；Activity/Runner/bootstrap credential 均拒绝。Omnigent 登录/Host
  credential 仍由 Omnigent 自己管理，两套 token 不互换，也不从 hostname/IP/cwd 推断 Machine。
- `status` 直接查询本机 service 和 Omnigent Server，不绕 OC App；默认不列 Session。文本/JSON 均先经过 OC 最小字段投影；`--sessions`
  显式加入经过白名单的 Session id/runner/status，JSON 永不返回 title、workspace、log path 或上游 error body。
- `leave` 先停止/disable service，再按 OC ownership receipt 卸载 pinned tool；保留 Omnigent 登录、Server
  registration、`RuntimeHostLink`、用户自己的 Claude/Codex/Hermes 登录态和工作目录。固定上游没有人工
  Host registration 的公开 delete API，因此 OC 不用私有 store/DB 强删；离场后 Host live truth 为 offline，
  link 由 operator 显式 repair/release 的后续用例处理。

### 6.2 安装策略

bootstrap 首轮“安装但默认不开启”；用户完成 login/pair 后显式 start。经过一轮稳定性验证后，可以把
pair 成功后的 start 设为默认。Linux systemd user、Windows service/task、macOS launchd 至少覆盖用户已有
Hand 的平台；不支持的平台明确报 unsupported。

安装器在调用 `uv tool install` 前必须验证 Node.js 22+；固定版的 Web 构建链和
Claude/Codex/Pi Harness CLI 均不支持 Node 20。预检失败不写 ownership receipt、不改
desired activation，也不启动 Host。

### 6.3 Gate M2

- install/noop/upgrade/rollback/uninstall 全部有离线包测试；
- 两台真实机器 Host 重启和用户登出/登录后能恢复连接；
- 安装过程不修改 shell profile，不搬运模型登录凭证；
- `leave` 不删除任何非 ledger-owned 文件。

**回滚**：Distribution 回滚到前一 release，Host 停止；现有 Hand/MCP/Runner 不受影响。

2026-08-29 本机真实安装收据：Node 20 预检下正确失败且无 receipt；使用并列的
Node 24 后，`uv tool` 从 clean 固定源安装 `omnigent 0.12.0.dev0 (8ad8c7bd)`，
receipt 为 mode 600/`activation=disabled`，真实脱敏 `status --json` 为空 daemon 集合。尚未用
真实用户登录启动 Host，因此两机 reconnect Gate 仍未通过。

单机无账号的 local-live 组件证据可重复执行：

```text
PYTHONPATH=. .venv/bin/python ops/deploy/selftest_omnigent_host_server.py
```

该命令只使用锁定 CLI、Node 22+、临时 HOME/XDG 和一次性固定镜像 Server，验证真实 Host WebSocket
online→offline、50 项 readiness 的有界 Provider 清洗；不读取用户登录态、不创建 Session、不连接当前 Server。
它不能替代两个真实账号 Host 的 service/reconnect/repair Gate。

---

## 7. M3：Cockpit Workbench 直连竖切

### 7.1 独立 origin 与 Cockpit 宿主

- Omnigent 使用自己的 HTTPS origin 与 ingress；Cockpit Gateway/Panel 不增加 Omnigent HTTP/WS route。
- Cockpit build-time 注入 `VITE_OMNIGENT_WORKBENCH_URL`，只允许独立 origin 的根 URL；拒绝
  credential/query/fragment、Cockpit 同源和子路径，生产必须是 HTTPS。
- Cockpit CSP `frame-src` 精确允许该 origin；Omnigent ingress 的 frame policy 只允许 Cockpit origin。
- 推荐 same-site 兄弟子域；若 iframe cookie 受限，使用“独立打开”完成登录，不把 bearer 放进 iframe URL。
- Omnigent ingress 日志禁止记录 query token、terminal bytes、prompt 或文件内容。

### 7.2 Web

- 新增一级 `Workbench` nav 与 route；保留 Cockpit shell、账户退出和返回业务页。
- 首轮使用隔离 iframe，保持上游 Web 原样；公开 embed 作为后续体验优化，不是上线前置。
- 支持与 Cockpit 现有静态部署兼容的 deep link：`?v=runtime&session=<provider-id>`；iframe 直接打开
  上游已核实的 `/c/<provider-id>` 路由。Provider id 使用封闭 URL-safe 字符集校验，OC 业务页只生成链接，
  不代理内容。若未来 Cockpit 部署确认 SPA fallback，再迁移为 path route。
- PC/手机保持 Session tree、chat、terminal、files/diff、approval 可用；手机不强求同时展示所有 pane。

### 7.3 关键 E2E

- Playwright 拦截网络：Workbench iframe src 必须是配置的 Omnigent origin；不得调用 Cockpit runtime、
  `/api/agent/runs` 或 OC App 中转 endpoint。
- A 用户不能看 B 用户 Session；伪造 header/cookie 无效。
- Omnigent unavailable 显示独立故障，不把整个 Cockpit 判死。
- 浏览器刷新、跨 tab、手机旋转、WS 重连后继续同一 Session。
- Action Chat 仍进入 Resident Hermes，导航和现有 GJ03 不回归。

### 7.4 Gate M3

用户能在 Cockpit 创建 Codex/Claude Code ad-hoc Session，在本机与 PC/手机继续；OC App 日志和 DB 均无这次
Session 操作记录。此时就已经交付“不登录机器切换”的第一份用户价值。

**回滚**：关闭 Workbench flag/URL；Omnigent 可继续在独立 origin 使用。

---

## 8. M4：Runtime Provider 只读面

### 8.1 Adapter

- 实现 `OmnigentRuntimeProvider` 的 capabilities/hosts/harnesses/sessions/get。
- 使用固定超时、有限分页、错误分类、capability probe；禁止无限拉全量 transcript/items。
- DTO 清洗绝对路径、credential、prompt、terminal 和 Provider 私有字段。
- list 读取做请求内批处理，不做跨请求“新鲜 cache”；需要缓存时返回明确 `observed_at/stale`。

### 8.2 Host 映射

- CLI pair 或 operator 显式创建 `RuntimeHostLink(provider_host_ref, machine_ref)`。
- 验证 machine_ref owner/trust scope；hostname、IP、cwd 都不能自动成为 Machine identity。
- Cockpit Infra 页可以同时显示 OC Machine 声明和 Omnigent Host live view，但必须标注来源。

### 8.3 Shadow 对账

`OC_RUNTIME_INVENTORY_SOURCE=shadow` 时，页面仍使用 Activity，后台只输出结构化 diff：

- Host/Hand 是否存在；
- executor/harness 是否可用；
- online/freshness；
- active Session 数；
- workspace/project 归属（只对稳定 ref，不比较绝对路径）。

Shadow 不写回 Activity，也不自动修正 Infra YAML。

### 8.4 Gate M4

- Provider 单元契约用固定上游 fixtures 全绿；
- live Host/Session inventory 与 Workbench 可见内容一致；
- Provider 停机返回 unavailable/unknown；
- OC 响应无 transcript、terminal、绝对路径和 token；
- 至少连续一周 shadow diff 可解释，无身份错配。

2026-08-29 live canary 还确认：固定上游的 `configured_harnesses` 是
`{harness: true|false|binary-missing|needs-auth|version-too-low}` 状态映射，不是 id list。Provider 只把字面
`true` 投影为可调度 Harness，同时保留经白名单清洗的 readiness 诊断；未知字符串不能成为容量。Runner
在 claim 前还必须验证精确 Host online、精确 `provider_harness=true`、精确 Agent id 存在且其 Harness
一致，禁止从 driver/显示名猜 placement。

**回滚**：禁用 Provider，Activity/Infra 读面保持现状。

---

## 9. M5：Runtime Role、binding 与自动管理面

### 9.1 Domain/Application

- 增加 `ManagedSessionBinding`、`RuntimeHostLink` schema/repository/CAS。
- 实现 Runtime Role inventory、create、update、interrupt、archive、delete、bind、release；fork 在获得与
  create 同等级的 durable idempotency/result fence 前不暴露。
- 注册到 Contexture composition root；MCP 只暴露稳定 Tool/Resource，不泄漏 Provider DTO 内部字段。
- Human HTTP 只服务 OC 业务 related-session 列表/deep link；Machine API 为 Runner 投影相同 Application。

### 9.2 Account 与 policy 编译

- Account 增加 `runtime-session` workload credential：project scoped、audience=OC MCP、expiry、可撤销。
- AgentSpec compiler 生成确定性 digest；先支持 Claude Code/Codex，Hermes 普通 Harness 随后。
- policy compiler 将 autonomy/trust/executor/workspace/egress/tool/cost 约束映射到 Server + AgentSpec + Session；
  缺少必需 capability 时 create fail closed。

### 9.3 Reconciler

- 新增显式 Worker 用例，不在 HTTP request 中全量扫 Session。
- 只处理带 OC intent tag 的 orphan、bound Session gone、已 release 的 retention；不收养人工 ad-hoc Session。
- 每次修复写 Audit receipt；Provider unavailable 时不改变 relationship。

### 9.4 Gate M5

- 同一 idempotency key 并发/重试只创建一个 Session；
- Provider 成功后杀死 OC App，reconcile 能收养 orphan；
- 人工 ad-hoc Session 不出现在 binding 表，founder 显式 bind 后才关联 Project/WorkItem；普通 Project
  principal 仅凭 Session id 不得收养；
- 非授权 project、跨 owner、放宽 policy、delete 无批准全部失败；
- Provider live status 从 API 读取，DB schema 确认无 status/transcript 字段。

**回滚**：停止 create capability/reconciler；binding 表是加法数据，可保留审计或导出后删除，不影响
Omnigent 原生 Session。

---

## 10. M6：Activity、Hand、Machine 真相源迁移

### 10.1 切换矩阵

| 当前字段/读面 | 新来源 | 迁移动作 |
|---|---|---|
| Activity AgentNode heartbeat/freshness/capacity | Omnigent Host/Session inventory | 对 linked Host 切 Provider read |
| Activity session sightings/candidates | Omnigent Session inventory | Provider 可见 Session 由新源产生 |
| Hand 安装、CLI version、登录可用、active capacity | Omnigent Harness/Host | 删除静态/heartbeat 的实时断言 |
| Hand executor allow/preference | OC Team/WorkItem | 保留并改用 executor kind |
| Machine online for agent work | Omnigent Host | Provider read |
| Machine owner/trust/platform/recovery | OC Infra YAML | 保留 |
| 非 Agent 组件健康 | Infra/Operations | 保留原 doctor/probe |

### 10.2 顺序

1. Panorama 支持 `source=omnigent|legacy-probe` 并保留 unavailable。
2. linked Host 按 closed allow-list 切 Omnigent；同一 Host 不再同时接受 Activity heartbeat 作为当前真相。
3. Execution routing 改为 `OC placement policy ∩ fresh Omnigent harness capability`。
4. WorkItem 的 `preferred_hand_refs/allowed_hand_refs` 增加 executor/placement 兼容读取，写新格式；提供一次性
   mapping/report，不凭名称猜测无法映射项。
5. 停止 linked Host 的 Activity session scanner/runner heartbeat 写入，保留未纳管机器 fallback。
6. 全量纳管后删除被替代表字段、probe hooks 和静态 HandSeat 实时属性；Activity 保留业务 panorama join。

### 10.3 不做的删除

- 不删除 `machine://...` 业务身份和 trust zone；
- 不删除 Role/Profile/roster；
- 不删除数据库/Storage/DMZ 的 health；
- 不迁移或复制历史 transcript；
- 不把 Omnigent Project 当 OC Project 映射表。

### 10.4 Gate M6

- linked Host 断开时 routing fail closed，未 linked Host 仍走明确 legacy fallback；
- Panorama 的 project/card/role 来自 OC join，session/host/harness 来自 Omnigent；
- 删除或更改静态 HandSeat 不影响 Provider 已知 runtime truth；
- 任一页面都能指出 `source/observed_at/availability`；
- 所有 WorkItem execution-policy 旧数据有确定性迁移报告和回滚导出。

**回滚**：按 Host allow-list 回到 Activity 读面；旧 probe 代码在 Gate 完成前不删除。已写的新 policy 字段
通过兼容 reader 回退，禁止双写两个格式。

---

## 11. M7：Runner 单 Card Omnigent 竖切

### 11.1 保留与替换

保留：

- Prefect deployment、flow attempt、retry、suspend/resume、checkpoint；
- OC Machine API heartbeat/claim/context/complete/block 的业务语义；
- Kanboard Card/DAG；Execution fencing；WorkItem ledger/acceptance；
- per-project concurrency 和幂等回报。

替换：

- `AcpDriver → Gateway /v1/runs` 改为 `Runtime Role create → Omnigent Session`；
- Runner 本地 workspace/process 管理改由 Omnigent Host/worktree/sandbox；
- per-Hand readiness 改为 RuntimeInventory Provider；
- Agent 交互用选中的 Omnigent Harness，ACP 只在该 Harness 内部需要时使用。

### 11.2 Flow 机械步骤

```text
claim_card
→ compile_context_and_runtime_intent
→ create_managed_session(idempotency=flow/card/purpose)
→ observe_session_snapshot_and_events
→ on elicitation: persist request id + suspend Prefect
→ resolve elicitation + resume
→ terminal success: signal complete
→ terminal failure/gone: retry or signal block by explicit policy
→ archive/release binding according retention
```

Prefect checkpoint 至少保存 binding ref、provider session ref、last stable request/event marker、pending request、
Card fencing identity。不要假设 Provider 提供无限事件 replay；恢复先 get snapshot，再续 live stream。

一个 Session 可以连续产生多个 elicitation；flow 对每个稳定 request id 循环执行
`block Card → suspend Prefect → validate answer.request_id → resume Session`，直到 terminal outcome。不能只暂停
一次后让第二个请求把 Card 留给已经结束的 flow。Worker 的观察循环只直连 Omnigent
snapshot/SSE/items；不以 `managed-session-get` 经 OC App 重复代理现场状态。OC App 只参与 create/control 和
Card 业务收敛。

### 11.3 HITL 单一展示

- Omnigent pending request 是 Provider 现场事实；Prefect suspension 是 durable wait authority。
- OC `/next`/Cockpit 投影同一个 stable request id；回答用幂等 command 同时 resolve Provider 与 resume flow。
- 人在 Workbench 已回答时，Runner 观察 resolved 后 resume Prefect；不得再次要求回答。
- synthetic `resolved_external` 只恢复 Prefect，不再向 Omnigent 重复提交 resolve；所有普通答案必须与当前
  `request_id` 精确匹配，旧答案和未知 option fail closed。
- 人只 steer/terminal 操作时不生成 OC business event；点击“人工接手 Card”才走 Execution CAS。

### 11.4 Live 故障矩阵

- Runner 在 create 前、create 后/binding 前、binding 后、HITL 前后、signal 前后分别 kill；
- Omnigent Server restart、Host disconnect/reconnect、Session Runner crash；
- Prefect server/worker restart；
- 用户从 Workbench interrupt/delete/fork managed Session；
- 两台 Runner 竞争同一 Card；
- duplicate/late terminal event、snapshot 与 stream 乱序；
- complete 与人工 takeover/取消并发。

### 11.5 Runner 身份

- Runner 直连面使用 Omnigent 自己签发的凭据，绝不复用 OC App bearer。首选 accounts 模式的 OAuth device
  grant：它带 `sessions` scope，只允许 health、Agent、Host、Session 等运行面路径，并可单 grant 撤销；不能
  调 admin/user-management API。`/api/version` 不在 delegated allow-list，因此 Runner readiness 使用
  `/health`，不能为了读版本而扩大权限。
- `runtime.auth_file` 可以读取官方 `omnigent login` 使用的、按规范化 Server URL 精确索引的
  `auth_tokens.json`。Runner 每次请求前检查 expiry，在官方同名 `auth_tokens.lock` 下通过公开
  `POST /oauth/token` 续期，并以 mode-600 原子替换保存轮换后的 token；其他 Server entry 必须原样保留。
  文件必须是 Runner 用户拥有的 mode-600 普通文件。不能同时配置 `auth_file` 与 `token_file`。
- `omnigent login` 产生的是 first-party 登录 grant，继承该用户完整 Session 权限；只适合专用、非管理员的
  Runner 账号。正式自动化优先为每个 Runner 做 device enrollment，使用可审计 `client_id` 和 30 天绝对期限；
  `token_file` 只作为静态 canary 兼容，不是长期生产方案。
- refresh 网络失败时，尚未过期的 access token 可继续用到 expiry；已过期则 fail closed 并要求重新授权。
  delegated refresh 会轮换，进程必须共享锁；不得把 refresh/access token 写入日志、runlog、checkpoint 或
  OC Object DB。

### 11.6 Gate M7

在一个 closed Project 中用一张真 Card、真实 Codex 或 Claude Code 完成：claim → Session → 改动 → HITL →
resume → complete，并保存 PC/手机观察证据。所有 kill/restart 用例不重复创建 Session、不重复 complete Card、
不误判 WorkItem 完成。

**回滚**：该 Project placement 切回 `acp-gateway`；Omnigent Session archive，binding 保留 receipt。

---

## 12. M8：Runner 扩面与旧胶水退役

### 12.1 扩面顺序

1. Codex 自动 lane；
2. Claude Code 自动 lane；
3. 普通 Hermes Harness lane；
4. 按 Project allow-list 逐步扩大；
5. 全量默认 Omnigent，旧 lane 只作为限期回滚。

每种 Harness 单独验证 create/resume/steer/interrupt/approval/clarify/terminal mapping，不因“同属 Omnigent”
假定行为一致。

实现约束：`OC_RUNNER_SESSION_PROVIDER=omnigent` 只把
`OC_RUNNER_OMNIGENT_PROJECTS` 中的 Project 路由到同 executor 的 Omnigent driver；不在闭集中的 Project
继续走原 ACP driver。空闭集必须是 no-op，不能解释成全量。`acp-gateway` 是显式全 Runner 回滚开关。
混合期 legacy heartbeat 只声明 legacy Project；Runtime Project 的 live presence 只来自 Omnigent Provider。

默认 `agent_mode=session-bundle` 不要求共享 Agent 六元部署收据。readiness 只核对目标 Host online 与 Harness
ready；claim 后 OC 从 authoritative WorkItem/Card/Role policy、显式 RuntimeHostLink 和 linked Machine platform
确定性编译 AgentSpec。Provider multipart 创建空 Session + session-scoped Agent，并在返回前验证精确 raw bundle；
binding 持久化 `provider_agent_ref/version`、`agent_spec_revision`、bare `agent_bundle_sha256` 和
`policy_revision`。Runner 在 Host launch 与 first message 前从 session-bound resource/contents 二次核对这些值及
sandbox/write/network/native-shell 语义。不一致立即 interrupt。固定 native coding Harness 无法证明
`shell=false`，编译器必须拒绝。

Runner 的 Host launch、snapshot/SSE/items、events 与 elicitation 均直连 Omnigent。首条 events POST 前先把
prompt digest 与 `dispatching` 写进 Prefect checkpoint；响应丢失后只收养 transcript 中唯一的 exact user
message，空 transcript 不自动重投。`agent_mode=registered-agent` 仅为既有 canary/manual template 兼容，仍要求
旧六元 operator receipt；它不是自动生产默认路径。

实际切流前必须生成 `oc.runner-omnigent-canary-preflight/1` receipt。preflight 是严格只读操作：核对闭集内
Project 的最终 driver、绝对 runtime workspace 声明、Runner identity 与 live Host/Harness placement；发现
allow-list 中存在未配置 Project 也拒绝。receipt 必须 mode 600 原子写入，且不得包含 server URL、token/auth
文件、workspace 路径或 policy 正文。session-bundle 模式保存 mode/Host/Harness 与 `acp-gateway` 回滚值；专属
Agent digest 只有每次 create 后才存在，不伪造为静态 preflight 事实。

人工 Workbench template / registered-agent 兼容部署不用维护上游 fork：`omnigent-agent-spec.py` 将审阅 YAML 物化为新 revision 目录和确定性
receipt；仅显式设置 `OC_OMNIGENT_AGENT_DIR` 时，Compose override 才让固定镜像走官方
`omnigent server --agent`。默认 Docker entrypoint 不变。官方注册会重新打包目录，因此 compiler
`source_bundle_sha256` 与 live tar digest 分开记录；Runner 从 bound contents 重算 semantic AgentSpec
revision，把两种 packaging 差异与策略篡改区分开。OC Provider 和 Runner 必须是同一 Omnigent automation
principal 的不同 grant，或具备显式 Session ACL；否则 create 成功后 Runner 直读必然 403。
`omnigent-up.sh` 在挂载前还会从 `config.yaml` 反向重编译并核对 instructions、source bundle、policy 与
mode-600 receipt；物化目录只追加新 revision，不允许就地编辑或把 placeholder 当作可改字段。

### 12.2 可删除清单

只有无调用、live parity 和回滚观察期结束后才能删除：

- `runner/oc_runner/drivers/acp.py` 中 Gateway 特有实现；
- `runner/oc_runner/gateway_client.py`；
- Runner 自己管理 worktree/subprocess 的已被覆盖部分；
- per-Hand readiness glue；
- 仅为旧 Runner session inventory 服务的 Activity heartbeat/probe；
- Cockpit 中重复的简化 terminal/files/session UI（若存在）。

Prefect、Kanboard、Machine API 的 claim/context/complete/block、Execution fencing、WorkItem runtime binding 不在
删除清单。AgentRun Hermes adapter 也不因 Runner 切换而删除，它仍服务 Resident Action Chat。

### 12.3 Gate M8

- 三种 Harness 各有真实 golden journey 与 session-scoped Agent receipt；
- 每种 receipt 证明 OC authority → multipart create → bound Agent raw bundle → Runner 二次校验一致；WorkItem、
  Card、Role、Machine platform 和 bundle 篡改负测均在 Host launch/first turn 前失败；
- Host launch 响应丢失可从 Session CAS 恢复；首消息响应丢失只收养 exact transcript，pre-send crash 不重放；
- `oc run canary-preflight` 在切流前 ready，receipt 脱敏且 mode 600；unknown Project/Host/Harness
  负测均 blocked；
- 连续观察期内重复 Session、重复 Card completion、HITL 丢失均为零；
- 旧 ACP/Gateway lane 调用为零，并已演练一次切回；
- 删除后 repo 全量测试、Runner restart、GJ01/GJ02/GJ03 全绿。

代码级 Gate 可重复执行：

```text
PYTHONPATH=. .venv/bin/python ops/deploy/selftest_omnigent_session_bundle_server.py
PYTHONPATH=. .venv/bin/python runner/tests/selftest_omnigent_session_bundle.py
```

第一条使用固定 Omnigent 镜像启动一次性、隔离的 Server，通过真实 HTTP 上传 OC 编译 bundle，证明空
Session 与 session-scoped Agent 单事务创建、绑定资源回读和原始 tar 字节验真；结束后删除测试容器，不连接
live DB、Host 或模型。第二条覆盖 Host launch/events 响应丢失、恢复不重建/不重发、pre-send crash 阻断与
首轮提交后人工 Workbench steer。它们是切流前的必要组件证据，不替代三种真实 Harness live journey。

**回滚**：删除旧 lane 前保留 release artifact；回滚是部署上一 release，不在新代码里永久保留双实现。

---

## 13. M9：统一多 Session 编排

单 Session 竖切稳定后，Runtime Role 才扩展到真正的统一编排：

```text
WorkItem Flow
→ create developer Session(role=dev)
→ wait for result/receipt
→ create reviewer Session(role=reviewer, parent/business refs)
→ accept 或 fork fixer Session
→ 汇总证据到 WorkItem ledger
→ 按 retention archive/release Sessions
```

OC 拥有 Role 顺序、业务目标、Session 依赖、自治、验收和最终 ledger；Prefect 拥有 flow/wait/retry；Omnigent
拥有每个 Session 及 parent/root runtime tree。Omnigent sub-agent tree 可以显示运行关系，但不自动变成 OC
roster 或 WorkItem DAG。

当前实现使用 `RuntimeSessionOrchestration` 只保存 step/binding/parent/role/outcome/evidence SHA-256，不保存
review 正文、transcript 或 terminal output。每一个 developer/reviewer/fixer attempt 都使用独立
`ManagedSessionBinding`；Prefect checkpoint 保存活动 step、Provider handle 和短期 summary。reviewer 的
`accepted` 只把 orchestration 推进到 `review-accepted`，只有独立的 `record://` WorkItem acceptance receipt
才能进入 `workitem-accepted`。Session 级失败按 `session_attempts` 重试，同一 fixer business round 的技术重试
不会偷吃新的 fixer round。reviewer 不只受提示词约束：Runner 请求把该 stage 的 filesystem ceiling 收窄为
`read-only`，OC App 从 WorkItem authority 重新编译并核对 policy revision；Runner 只能收窄、不能扩大权限。
整个能力由 `runtime.orchestration.enabled=false` 默认关闭。

`retention=keep` 保留全部 Session；`retention=archive-release` 在 reviewer 接受后逐 binding archive Provider
Session，再 release OC relationship，最后 release orchestration。每次 archive/release 都写 Prefect checkpoint；
中途 worker 消失后按 Provider live state 和 binding revision 继续，已完成 Session 不重跑。Provider 不可达时
失败关闭，绝不先 release 再丢失可归档对象。

`runtime/orchestration-usage` 按 step 的 binding 实时读取 Omnigent Session snapshot，并把 token/cost 聚合到同一
WorkItem/Project ref。返回值同时报告 priced/unpriced/token-reported coverage；混合未定价 Session 时只汇总
已知 priced cost，`complete_pricing=false`，绝不把未知解释为零。usage 不写 orchestration 表，raw model id 也
不越过 Provider adapter。

代码级恢复证据可重复执行：

```text
PYTHONPATH=. .venv/bin/python oc_app/tests/check_runtime_orchestration.py
PYTHONPATH=. .venv/bin/python runner/tests/selftest_omnigent_orchestration.py
PYTHONPATH=. .venv/bin/python runner/tests/integration/test_prefect_main_flow.py
PYTHONPATH=. .venv/bin/python ops/deploy/selftest_omnigent_orchestration_server.py
```

前两条覆盖真实 Object DB ledger、CAS、响应丢失后的终态幂等、Session retry、严格 reviewer JSON、checkpoint
restart 和 OC DB 无正文；第三条在一次性 Prefect Server 上执行生产 `card_flow` 的 worker kill/resume，证明
新增路线没有改变 Prefect 的 durable wait/retry authority。第四条在固定镜像的一次性真实 Server 上创建四个
独立 Session+Agent，走公开 HTTP 完成 usage live join、archive、binding/orchestration release 与 delete；它不启动
模型，因此仍不替代生产 identity 下的三种真实 Harness journey。

### Gate M9

- developer/reviewer/fixer 三 Session 可重复恢复；
- 任一 Session 失败只按 flow policy 重试，不破坏已完成证据；
- reviewer 的 AgentSpec 由 OC 强制为 read-only，且接受不直接完成 WorkItem，仍经过 OC acceptance；
- 成本和 usage 可按 binding 聚合到 WorkItem/Project，但原始 usage authority 仍为 Omnigent。
- archive-release 在任一点中断后可恢复，不重复执行已完成 Session，也不在 Provider unknown 时释放 binding。

**回滚**：停用多 Session flow，Runtime 单 Session 能力保持。

---

## 14. M10：Resident Hermes 可选投影

这是独立可选阶段，不是统一工作台上线条件。

### 14.0 固定版本审计结论

`8ad8c7bd7` 当前不能安全完成这一阶段：

- `omnigent hermes` 创建/恢复的是 Omnigent conversation，并由 daemon runner 启动或重用 runner-owned tmux；
- `_auto_create_hermes_terminal` 会为每个 Omnigent Session 写独立 `HERMES_HOME`，复制用户的 model/provider
  认证配置，再启动一个新的 `hermes` TUI；terminal 已退出时 cold resume 仍会重新启动 Hermes；
- `/v1/imports` 只接受 Claude、Codex、Kimi、Kiro、OpenCode、Pi、Qwen，既不接受 Hermes，也只是复制规范化
  transcript，不是附着同一 live process；
- `external_session_id` 是 Omnigent-owned native Harness 的 resume/fork 关联字段，不构成外部 Resident
  process/Home 的所有权或同一性证明。

因此本阶段当前状态是 **blocked-by-upstream-seam**，不是“代码里造一个 observer id 就算完成”。普通人工
Hermes Session 仍可像 Claude/Codex 一样使用 Workbench，也可通过 founder-only `bind-session` 建立业务关联；
但它不得标成 Resident。真正进入 M10 前必须有一个公开、只读的 Resident bridge，至少签发
`native_session_identity + home_identity + process_identity + observer_only` 证明，并保证不 spawn、不复制 Home、
不改变 cron/IM/webhook/Action Chat。该证明进入独立 ADR/API 后才实现 observer link。

### 14.1 允许做

- 把 Resident 的一次 native run 注册/关联为 Workbench 可观察 Session；
- 在 Workbench deep-link 到同一 Resident native session；
- 复用 Omnigent terminal/files 观察能力，前提是不复制 Home。

### 14.2 禁止做

- 不把 cron clock、IM/webhook listener 搬进 Omnigent Scheduled Task；
- 不创建第二份 Resident Home/SOUL/memory/credential；
- 不让 Omnigent Project/AgentSpec 成为 Resident profile authority；
- 不因 Workbench 可见就删除 AgentRun/Action Chat，除非另有完整替代 ADR 和 parity 证据。

### Gate M10

GJ03：真实 IM 往返、Schedule list/create/run-now/status、Action Chat、多轮 native session continuation、Home
identity 全部与接入前一致。任何一项损失就保持现有 adapter 并存，不强行收敛。

**回滚**：移除 observer/controller 关联，Resident 继续现有路径。

---

## 15. 测试与验收总矩阵

### 15.1 分层测试

| 层 | 必测内容 |
|---|---|
| Domain | binding/ref/relationship/CAS/idempotency/authorization 纯规则 |
| Adapter contract | 固定 commit API fixtures、分页、错误映射、capability missing、DTO 清洗 |
| Component | Server + DB + fake/real Host、backup/restore、OIDC/header ACL |
| Runner integration | Prefect restart、Host/Server failure、HITL、duplicate event、Card fencing |
| Browser E2E | API/WS 路由、无 OC App 中转、desktop/mobile、跨用户、刷新重连 |
| Live Hand | Claude Code/Codex/Hermes 真实登录态与真实模型内容收据 |

### 15.2 Golden Journeys

**GJ01：人工跨端**

- Windows 或核心机上的 Claude Code/Codex Session；
- 本机、PC Cockpit、手机 Cockpit 进入同一 Session；
- 查看 terminal/files/diff，完成一次 approval；
- Agent 经 OC MCP 读取 Project 并提交 scoped 业务动作；
- Workbench 网络不经过 OC App，OC DB 无 transcript。

**GJ02：自动与人工同台**

- 两个 Runner 竞争只 claim 一次；
- Prefect 经 Runtime Role 只创建一个 managed Session；
- 用户从手机观察/steer/回答 HITL；
- Runner 重启后恢复，Card 只 complete 一次；
- WorkItem 仍需独立验收。

**GJ03：Resident 保真**

- Cockpit Action Chat 多轮可用；
- 真实 IM/webhook 往返；
- Schedule create/run-now/status；
- Resident Home/SOUL/native memory 和唯一身份不变。

### 15.3 安全负测

- browser 伪造 identity header、cookie fixation、WS 未鉴权升级；
- A principal list/get/control B Session；
- Runtime workload 越权 Project/Role/Machine；
- Session 试图放宽 Mode A policy ceiling；
- symlink/path traversal/absolute path 泄露；
- AgentSpec/prompt/日志中出现 credential；
- Windows sandbox 被标成与 Linux 同强；
- delete/fork/archive 绕过审批或 expected revision；
- ad-hoc Session 被 reconciler 自动收养。

---

## 16. 可观测性与收据

OC 管理动作至少关联：

```text
principal_ref, binding_ref, provider_session_ref, provider_host_ref,
project/workitem/card/role refs（可空）, executor_kind,
prefect_flow_run_id（可空）, intent/idempotency key,
agent_spec_revision, policy_revision, trace_id,
action/result, observed_at
```

Omnigent 原生运行指标保留在其自身：Session status、Host connection、usage/cost、terminal/transcript。
Cockpit 可以组合显示，但日志和 OC Audit 不记录 prompt 正文、terminal bytes、文件内容、绝对用户路径、
credential。跨系统 trace 依靠稳定 ref/correlation id，不依靠复制 payload。

报警至少区分：Omnigent Server down、DB down、artifact down、Host disconnected、Harness unavailable、Session
failed、Runtime binding orphan/gone、Prefect flow failed。不得汇总成一个“Agent 集群异常”而失去诊断价值。

---

## 17. 数据迁移、备份与保留

### 17.1 不迁移正文

旧 Claude/Codex/Hermes transcript 不批量导入 Omnigent；需要继续的 Session 通过上游 native session id/adopt
能力逐个接入。Activity 旧 sightings 可按原 retention 到期删除，不转换成 Omnigent conversation items。

### 17.2 binding 备份

Managed binding 和 Host link 属于 OC Object DB，跟随现有备份；Omnigent DB/artifact 按外部 authority 独立
备份。恢复顺序：Omnigent DB/artifact → Server → Host reconnect → OC DB → binding reconcile。恢复演练必须
覆盖 provider id 保持和 gone/orphan 报告。

### 17.3 删除与 retention

- OC Project 删除不级联删除 Omnigent transcript；先 release/archive binding。
- Session delete 受 Omnigent retention 和 OC 高影响审批共同约束，但真实删除由 Provider 执行。
- binding 可长期保留最小 receipt；provider content 删除后标 gone，不伪造可恢复。
- 人工 ad-hoc Session 完全服从 Omnigent retention，OC 无需记账。

---

## 18. 完成定义

只有以下条件全部成立，才能宣布“Omnigent 已成为 OC 统一 Agent 运行平面”：

- M0–M8 Gate 全部通过并保存真实证据；
- Cockpit PC/手机完整 Workbench 已上线，运行流量不经过 OC App；
- OC Runtime Role 能幂等管理 Session，Object DB 无 live state/transcript 副本；
- linked Host 的 Activity/Hand/Agent Machine 实时真相已切 Omnigent，旧写链已删除；
- Prefect Runner 三种 Harness 已稳定切换，旧 ACP/Gateway glue 已退役；
- Goal/Project/WorkItem/Team/Acceptance 和 Prefect/Kanboard authority 未漂移；
- Resident Hermes GJ03 无回归；
- 上游升级、备份恢复、Host repair、Provider 故障 runbook 已演练；
- `docs/design/`、glossary、external catalog 和相关 ADR 已回写当前 canon，本文转为实施档案。

M9 多 Session 编排和 M10 Resident 投影是后续增益，不阻塞统一运行平面的第一版完成。
