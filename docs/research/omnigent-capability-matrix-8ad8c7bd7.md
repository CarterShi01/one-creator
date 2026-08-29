# Omnigent `8ad8c7bd7` Runtime Capability Matrix

> ⚠️ 历史调研档：这是固定 commit 的证据快照；当前架构事实以 `docs/design/` 与 ADR 0122 为准。
>
> 核查日期：2026-08-29。证据来自 vendored exact source、运行中 Server `/openapi.json` 与本机 live
> contract；不是对未来版本的推测。Server 报告版本 `0.12.0.dev0`。

## 结论

该版本足以承担 Host/Harness/Session authority、Workbench 和已有 Session 的控制；但**不能直接满足 OC
自动 create 的 exactly-once gate**。`POST /v1/sessions` 没有 `Idempotency-Key` 合同，list endpoint 也不能按
OC intent label 做服务端精确查询。OC 不得在超时后盲目重发 create。

首轮采用 OC Object DB 的 `runtime_session_intent` reservation/outbox：唯一 idempotency key 先抢占；请求带
`oc.intent=<digest>` label；超时只进入 reconcile，不重发；reconciler 通过有限分页收养已创建 orphan。
本轮源码深挖还确认 create route 先 `create_conversation()`、后 `set_labels()`，而 conversation store 本身可能
分别提交 AP row 与 metadata row。因此 label 是恢复线索，不是原子服务端幂等键；在两次写之间失败可能留下
无 `oc.intent` 的孤儿。OC 采用 `reserved → dispatching → committed/unknown` 的 durable send fence 保证
最多 POST 一次，但结果 `unknown` 只能收养或人工裁决，不能谎报 exactly-once。固定 multipart create 已原子
创建 Session 与专属 Agent；上游 idempotent create/result lookup 现在是消除网络 unknown 窗口的增强，而不是
pre-start policy 安全门。最小通用 patch 应优先 upstream，不能在 Adapter 中伪造成功。精确的公开 API、持久化 saga 和 kill-point 测试见
[`omnigent-idempotent-create-contract.md`](omnigent-idempotent-create-contract.md)。

## Inventory 与控制

| 能力 | 固定版本 | OC 使用裁定 | 证据 |
|---|---|---|---|
| List/Get Host | 支持；含 online/offline、Harness readiness map、sandbox provider | Provider 清洗后读；只有 readiness literal `true` 可投影为容量；hostname 不成为 Machine identity | `GET /v1/hosts[/{id}]` |
| Host NAT 主动连接 | 支持 WebSocket tunnel | 每个 OS account 一个官方 Host；Host 直连 Server | `omnigent/host/` 与 Server host registry |
| Harness catalog | 支持，live Server 当前返回 9 个顶层 descriptor | 保留 integration/auth/resume/elicitation/interrupt/subagent 摘要 | `GET /v1/harnesses` |
| List Session | cursor、limit、agent/project/kind/archive/search | Provider 最大单页 200；不请求正文 search | `GET /v1/sessions` |
| Get Session | 支持关闭 items/liveness/refresh | OC 固定 `include_items=false`，不复制 transcript | `GET /v1/sessions/{id}` |
| Create Session | JSON existing-agent 与 multipart Agent bundle；multipart 在一个 DB transaction 中创建 Session + session-scoped Agent 并返回二者 id | 自动路径使用 multipart 创建空 Session，Provider pre-start 回读 raw bundle；默认仍由部署开关控制 | `routes/sessions/routes_core.py` |
| Bound Agent/contents | Session-scoped Agent metadata 与原始 `.tar.gz` 可按 READ 权限读取 | Runner 创建/恢复后核对 id/version/harness/bundle SHA-256，并从 config 复核 policy revision 与 sandbox；不把 bundle 复制进 OC | `GET /v1/sessions/{id}/agent[/contents]` |
| Custom template registration | 官方 CLI `server --agent <dir>` 启动时按 name 幂等注册/更新，Docker entrypoint 本身未透传该 flag | 可选 Compose override 使用同一固定镜像的官方 CLI；默认 entrypoint 不变，不 import 私有 store | `omnigent/cli.py::_preregister_agent`（CLI public surface） |
| Create network idempotency | **不支持 client key/result**；multipart 内部内容原子 | send fence 保证 at-most-one POST；unknown 只 reconcile/operator；不宣称 exactly-once | create route 无 header/key/result store；multipart transaction 已覆盖 Session/Agent/metadata/labels |
| Intent tag/filter | create labels 支持；list 不能按 label filter | 写 digest label；reconcile 有限分页；规模 gate 后考虑上游 patch | `SessionCreateRequest.labels` 与 list query 参数 |
| Update/archive | PATCH 支持 title/labels/model/effort/archived 等 | OC 只开放白名单字段；archive 是 Provider 动作 | `PATCH /v1/sessions/{id}` |
| Fork | 上游支持，可换 Agent/模型/effort，复制历史 | Workbench 可直用；OC managed control 暂不宣称支持，需先补与 create 同级的幂等/orphan fence | `POST /v1/sessions/{source}/fork` |
| Interrupt | 通过 transient event 支持 | `POST .../events {type:"interrupt"}`；receipt 不存 payload | `routes_events.py` / Web `interrupt()` |
| Stop/retry runner | transient control event 支持 | Runner 恢复策略用，Workbench 普通操作直连 | `stop_session` / `retry_session` event |
| Delete | owner-level，清 session/resources，可选 worktree cleanup | 高影响动作，Runtime Role 授权；默认不删 branch | `DELETE /v1/sessions/{id}` |
| SSE | snapshot + live tail，**无 replay** | 恢复先 GET snapshot，再订阅；不能把 stream 当 durable log | `GET /v1/sessions/{id}/stream` docstring |
| Terminal/files/diff | 支持专用 resource API/WS | 只留在 Workbench 直连线，OC App 不代理、不落库 | `/resources/*` endpoints |

## 身份、ACL 与 policy

| 能力 | 固定版本 | 约束 |
|---|---|---|
| Accounts auth | password session cookie + device/OAuth bearer | Browser cookie 与 OC workload bearer 不混用；token 用 root-only file seam |
| Session permissions | read/edit/manage + owner；sharing endpoints | Workbench ACL 在 Omnigent；OC Runtime 在 M5 binding 前 global inventory founder-only |
| Host ownership | Host list/launch 按 authenticated user | Runtime Host link 仍必须由 founder 显式映射到 `machine://` |
| Manual Host removal | 无人工 Host registration 的公开 delete API；stop 后 row 保留 offline | `oc omnigent leave` 不 import 私有 HostStore/直写 DB；OC link 与 offline row 保留，未来补公开 release/repair seam |
| Trusted origin/CSRF | create 等 mutation 校验 JSON/multipart 与 Origin | Gateway 不允许浏览器伪造 identity header；server-to-server 无浏览器 Origin |
| Policy registry/session policy | 支持 ALLOW/DENY/ASK 与 session policy | OC compiler 只能收紧 server ceiling；缺 capability 时 fail closed |
| Sandbox/worktree | external Host 与 managed provider，git worktree 支持 | 首版外部 Host；Windows 强度单独声明，不做等强承诺 |

## Harness 关系

- Codex descriptor：`cli-subprocess`、JSON-RPC elicitation、warm reattach、interrupt。
- Hermes descriptor：`cli-subprocess`、hook elicitation、cold-only resume、interrupt。
- Claude 有 SDK/native 等 setup path；真实 Hand gate 仍需安装 Host 后分别跑 Claude Code/Codex/Hermes。
- ACP 是若干 Harness 的 `integration_mode=acp-subprocess`，不是 Omnigent 或 OC 的总编排协议；Codex、Hermes
  等并不因此强制经过 ACP。

### Resident Hermes attach 审计

固定源码没有“把已经常驻的外部 Hermes 进程/Home 只读登记为 Session”的公开接口：

| 候选能力 | 源码实际语义 | OC 裁定 |
|---|---|---|
| `omnigent hermes --resume` | resume 参数是既有 **Omnigent conversation id**；活 terminal 才 reattach，已退出则 cold-start 新 Hermes TUI | 只能恢复 Omnigent-owned Session，不能收养 OC Resident |
| `hermes-native` | runner 创建 tmux，写每 Session `HERMES_HOME`，复制 inference 配置并启动 `hermes`；forwarder/approval mirror 也由 runner 管 | 会产生第二执行实例/Home，禁止当 Resident observer |
| `/v1/imports` | `ImportSource` 仅有 `claude/codex/kimi/kiro/opencode/pi/qwen`；把本地记录规范化复制为 Omnigent Conversation | 不支持 Hermes；即使支持也不是同一 live session |
| `external_session_id` | native Harness 的 resume/fork pointer，由 Omnigent runner/forwarder 捕获或设置 | 不是外部 process/Home ownership proof |
| founder `runtime/bind-session` | OC 只给已存在 Provider Session 增加业务关系，不改变 Provider 运行方式 | 可绑定普通人工 Hermes Session；不能给它增加 Resident 语义 |

所以 M10 目前明确标为 `blocked-by-upstream-seam`。可接受的未来 seam 必须是公开、observer-only、无 spawn、
无 transcript/Home copy，并由 Resident 侧证明 native session、Home 和 process identity；在此之前 AgentRun、
Action Chat、Schedule、IM/webhook 和 Resident 唯一 Home 全部保持现状。

## Live evidence（本机 canary）

- exact source verifier：通过；image `one-creator/omnigent-server:8ad8c7bd7` 构建成功。
- Server + PostgreSQL：healthy；仅绑定 `127.0.0.1:6767`。
- `/health`：`{"status":"ok"}`；`/api/version`：`0.12.0.dev0`。
- bearer live read：初始 0 Host、9 Harness、0 Session，OC sanitized Adapter 返回 available。
- 隔离容器 Host 通过真实 WebSocket 注册 online；live Host payload 含 50 条
  `true|false|binary-missing|needs-auth|version-too-low` readiness，Adapter 只投影其中 10 条 literal-true，
  未知状态不泄露也不形成容量。canary 停止后同一 registration 正确变为 offline。
- founder client credential 经窄 `POST /v1/runtime/host-links`，穿过 OC HTTP 授权、已声明 Machine 校验和
  live Provider Host 校验后写入隔离 Object DB；Activity/Runner credential 负测拒绝。
- Runtime Role live mutation：用内置 `codex-native-ui` Agent 创建 unbound Session，获得 `idle` snapshot，
  binding 后经 expected-revision delete 标记 `gone`；测试 Session 已从 Provider 删除。该证据只证明
  Server/API/binding control，不冒充真实 Codex Harness 执行。
- Cockpit isolated iframe：Vite production build 通过；51 项 Workbench/交互定向契约及 Cockpit 全量 122 项
  Playwright 全绿；业务
  deep-link 使用 Cockpit `?v=runtime&session=<id>`，浏览器直达已由源码核实的上游 `/c/:id`。
- authority backup：PostgreSQL custom dump + artifact tar 已生成并通过 closed manifest/SHA-256；同一备份在
  一次性 tmpfs PostgreSQL 中恢复出 18 张应用表和 84 个 artifact 条目，live authority 未停写。
- OC Host installer 在 Node 20 下于任何下载/receipt 前 fail closed；Node 24 从 clean 固定源真实安装成功，
  mode-600 receipt 保持 `activation=disabled`，脱敏 `status --json` 返回空 daemon 集合。
- Runtime create 的部署门分为 `disabled|canary|production`：默认 disabled；production 还要求 WorkItem、
  linked Machine platform 与 AgentSpec compiler 接线。固定上游 multipart 已提供 pre-start Session+Agent
  原子事务，网络 unknown 仍按 at-most-once + operator reconcile 处理。Runner HTTP 在 fail-closed 下返回 503 并释放
  外层幂等 fence，配置修复后相同请求键可恢复；Provider POST 响应不确定时返回的 `state=unknown` 同样不被
  HTTP replay cache 冻结，后续同键请求可重新进入 Runtime intent reconciliation，但 durable send fence 禁止
  第二次 POST。
- Prefect Gate-2 在一次性 Server 上实际完成 `PAUSED → kill worker → resume → restart worker → COMPLETED`，
  journal 仅有 `claim → acp_run → signal_done` 各一次；证明 durable flow/retry/HITL 仍由 Prefect 承担，
  不因 Omnigent 接管 Session authority 而漂移。
- Storage custody 全套自测通过：Catalog v2 明确区分 Omnigent DB/artifact，普通 OC 逻辑禁止解析 provider data，
  provider migration、snapshot/Git/Object DB backup 与 restore 均保持原有 fail-closed 边界。
- OC 编译出的确定性、无 credential/workspace 的 AgentSpec bundle 已通过固定版本 Server 容器内的上游
  `parse + validate`；bundle 仅经 stdin 进入一次性临时目录，不挂载 OC workspace、不写 Omnigent DB。

## 尚未满足的 M0 live gates

1. 两台真实异构 Host 的 NAT reconnect / Server restart；
2. Claude Code、Codex、Hermes 各一条 create/resume/interrupt；
3. 公网 ingress 下两个真实浏览器账户、trusted-header 伪造和 server policy ceiling 负测（隔离 Server
   组件的双用户 ACL 六项合同已经通过）；
4. 390px 上真实 chat/approval/terminal/files/diff（目前只验证 Cockpit 宿主和 iframe 直连）；
5. create timeout/orphan recovery 的 reservation/reconcile 故障注入。

这些缺口保持显式，不用 fake harness 或单机空 inventory 宣称 Gate 已完成。
