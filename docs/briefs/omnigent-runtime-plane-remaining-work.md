# Omnigent × OC：剩余工作与实机放行手册

> 状态：待完成；截至 2026-08-29，LIVE-01—LIVE-09 为 `pending`，LIVE-10 为
> `blocked-upstream-seam-optional`。
>
> 目的：把已经实现的默认关闭竖切，推进到可审计、可回滚的真实环境放行。本文只记录尚未完成的工作、
> 外部前置条件、执行顺序和收据标准；已经落地的设计与代码分别见
> [`omnigent-runtime-plane-detailed-design.md`](omnigent-runtime-plane-detailed-design.md) 和
> [`omnigent-runtime-plane-implementation-plan.md`](omnigent-runtime-plane-implementation-plan.md)。
>
> 权威状态：[`omnigent-runtime-plane-gates.json`](../evidence/omnigent-runtime-plane-gates.json)。本文中的勾选项
> 不是权威状态；只有真实环境收据通过并同步更新 Gate 账本，才算完成。

---

## 1. 当前边界

当前分支已经完成 M0—M9 的代码竖切和本地/隔离组件验证，但尚未授权生产切流：

- OC 基线固定为 `850d9a71bfc12cb49ebf0abbe0dcc24a9ec4d901`；Omnigent 源码和镜像固定为
  `8ad8c7bd7a81beff577d4a42c6d7d197155a9a7e`。
- 官方 Omnigent Host 的真实 WebSocket online/offline、固定镜像 Server、Session bundle、编排、ACL、
  Cockpit 组件与浏览器自动化已经在隔离环境验证。
- 这些验证没有覆盖两台真实 Host、真实 Claude Code/Codex/Hermes 登录态、两个真实浏览器账户、生产 TLS/身份链、
  异机备份和授权破坏性恢复窗口，所以不能替代 LIVE Gate。
- 当前真实 canary preflight 收据为
  `.oc/verification/20260829T-omnigent-current-machine-preflight.json`，`ready=false`，阻断项为：
  `runner.runtime.session_provider_not_omnigent`、`runner.runtime.canary_projects_empty`、
  `enabled Runner requires an explicit stable runner_id`。这是正确的 fail-closed 结果，不应手改收据。
- 默认必须保持：

```text
OC_RUNTIME_MANAGED_CREATE=disabled
runtime.orchestration.enabled=false
legacy_runner_lane_retained=true
```

在 LIVE-08 完成以前，不删除 ACP/Gateway legacy lane，不把 `canary` 扩成 `production`，不让 OC App 代理
Workbench 的浏览器数据面。

---

## 2. 开工前必须准备的外部条件

这些条件无法由仓库内单元测试代替。执行者先登记责任人和可用时间，不把 token、cookie、绝对 Home 路径写进文档或收据。

| 编号 | 外部条件 | 最低要求 | 用于 |
|---|---|---|---|
| P1 | 生产 Omnigent origin | TLS、稳定 DNS、独立数据库与 artifact、loopback Server、受控 ingress | LIVE-01—09 |
| P2 | 专用 workload identities | OC Provider 与每个 Runner 使用独立、最小 scope、可撤销、有期限的 OAuth grant | LIVE-02/04/06/07/09 |
| P3 | 两台真实 Host | 不同 OS account 或机器；每台有稳定 `machine://` ref、Node.js 22+、至少一种真实 Harness | LIVE-01/02/06 |
| P4 | 三种 Hand/Harness 登录态 | Claude Code、Codex、Hermes 各自真实可执行；不共用伪造状态 | LIVE-02/07/09 |
| P5 | 两个浏览器账户 | owner 与非 owner，均可在桌面和 390px viewport 登录 | LIVE-03/04 |
| P6 | 闭集 canary Project/Card | 可失败、可回滚，不承载不可重试生产任务；明确 Host/Harness placement | LIVE-02/07/08/09 |
| P7 | 异机备份 custody | 不与 Server/DB 同故障域；有校验、保留期和责任人 | LIVE-05 |
| P8 | 授权恢复窗口 | 允许停止测试 Server、重建目标数据库并执行 destructive restore | LIVE-05 |
| P9 | 观察窗口 | 连续时长由发布负责人预先写入收据，期间能查询 legacy lane 调用和重复完成指标 | LIVE-08 |

任何一项缺失，只执行不依赖它的 Gate；不得用本机管理员 token、单 Host 或 fake Harness 把状态改为 `passed`。

---

## 3. 推荐执行顺序

```text
LIVE-04 生产身份/TLS/Ingress
  ├─→ LIVE-01 双 Host 生命周期
  ├─→ LIVE-03 双账户跨端 Workbench
  └─→ LIVE-02 三种真实 Harness
          ├─→ LIVE-06 大 inventory + shadow
          ├─→ LIVE-07 真 Card 故障矩阵
          └─→ LIVE-09 多 Session 编排

LIVE-05 异机备份/恢复窗口 ───────────────┐
LIVE-01/02/03/04/06/07 全部通过 ────────┼─→ LIVE-08 观察、回滚、legacy 删除裁决
                                         └─→ 生产切流裁决

LIVE-10 Resident bridge：独立可选线，等待上游公开 seam，不阻断首轮 Runtime Plane。
```

理由：先证明身份与网络边界，再把 Host 和用户接入；先证明单 Session 的三种 Harness 与失败恢复，再验证大规模读面、
多 Session 编排和最终切流。LIVE-05 可以并行准备，但破坏性恢复只能在授权窗口执行。

---

## 4. 统一收据规则

每个 Gate 建一个独立目录，建议位于受控验证存储而不是 Git：

```text
<verification-root>/<UTC timestamp>/
  environment.json
  live-01-host-lifecycle.json
  live-02-harness-journeys.json
  ...
  live-09-orchestration.json
  attachments/
```

每份 JSON 收据至少包含：

```text
schema, gate_id, result, started_at, finished_at,
oc_release, omnigent_source_lock, environment_ref,
principal_refs, machine_refs, project_refs,
checks[], evidence_digests[], rollback_result,
redactions[], operator_ref, reviewer_ref
```

约束：

- `result` 只允许 `passed|failed|blocked`；任何 required check 缺失都不能写 `passed`。
- identity、Machine、Project 使用稳定 opaque ref；URL 只记录 origin class 或不可逆 digest。
- 不记录 token、cookie、auth 文件内容/路径、prompt/transcript/terminal bytes、文件正文、用户绝对路径或策略正文。
- 截图、HAR、日志先脱敏，再把 SHA-256 写进主收据；原件进入有权限和保留期的 evidence storage。
- 收据用 mode 600 和原子写；由不同于执行者的 reviewer 复核。
- Gate 失败先执行本节指定回滚，再保留失败证据；不能覆盖或删除失败收据。

---

## 5. LIVE-04：生产身份、TLS 与 Ingress

### 前置

- P1、P2、P5 已准备。
- 已基于 `ops/deploy/omnigent-ingress.nginx.example.conf` 生成环境配置。
- Server 仍只监听 loopback；公网只暴露受控 ingress。

### 执行

1. 证明 TLS chain、HTTPS redirect、WebSocket upgrade 和长连接超时设置。
2. 证明浏览器 cookie 的 `Secure`、`HttpOnly`、`SameSite` 与实际跨 origin 方式一致。
3. 证明 Cockpit frame/connect CSP 只允许目标 Omnigent origin，Workbench 请求不经过 OC App。
4. 若使用 trusted header，证明 ingress 会删除客户端伪造值并只由受信代理注入；否则证明该能力关闭。
5. 用 owner、非 owner、匿名用户分别执行 list/get/control；验证跨用户不可枚举、只读 grant 不能控制、owner-only
   动作不能被 EDIT grant 执行。
6. 用专用 OC Provider 和 Runner grants 验证允许的 `/health`、Host、Agent、Session 范围；验证撤销、过期、refresh
   失败时 fail closed，且不会回退到管理员静态 token。

### 通过标准

- TLS、cookie、CSP、WebSocket、ingress ACL 和 workload identity 全部有真实请求证据。
- 浏览器、OC Provider、Runner 三类身份边界互不冒充；无共享管理员凭据。
- 伪造身份 header、无 grant、越权 Session 控制的负测均失败。

### 回滚

撤销新 grants，移除 ingress route，保持 loopback Server；Runner 继续 `acp-gateway`，Workbench flag 保持关闭。

---

## 6. LIVE-01：双真实 Host 生命周期

### 前置

- LIVE-04 已通过。
- P3 的两台 Host 均安装当前 OC client release，PATH 中 Node.js 为 22+。

### 每台 Host 执行

```text
oc omnigent install
oc omnigent login --server https://<runtime-origin>
oc omnigent pair --server https://<runtime-origin> --machine machine://<declared-ref>
oc omnigent status --json
oc omnigent restart
oc omnigent status --json --sessions
oc omnigent repair
oc omnigent status --json
```

随后分别验证：OS account 重新登录后的服务存活、网络短断后的 reconnect、Server restart 后 reconnect、Host
停止时 inventory 变为 unavailable/unknown 而不是伪在线。status/log 收据必须脱敏。

### 通过标准

- 两台 Host 都完成 install、pair、service restart、断网 reconnect、Server restart reconnect 和 repair。
- `machine://` 映射稳定且不依赖 hostname/IP/显示名猜测；不会注册重复 Host。
- Host 离线不使 OC App 或 Cockpit 展示陈旧 heartbeat 为在线。

### 回滚

执行 `oc omnigent stop`；必要时 `oc omnigent leave` 撤销 pairing。不得删除 Host 上其他 Hand 的 Home 或登录态。

---

## 7. LIVE-03：双账户桌面与手机 Workbench

### 前置

- LIVE-04、LIVE-01 已通过；P5 可用。
- Cockpit `OC_COCKPIT_WORKBENCH_ENABLED` 只对 canary 用户开启。

### 执行矩阵

两个账户分别在桌面与 390px viewport 完成同一真实 Session 的：

- session list、刷新重连与 `/c/:id` deep-link；
- chat/steer；
- 一次 approval/elicitation；
- terminal 输入与 resize；
- files 浏览和 diff；
- iframe 与“独立打开”两种入口。

同时采集浏览器 network 证据，证明浏览器直连 Omnigent origin，OC App/Cockpit Gateway 未中转 transcript、terminal、
files 或 WebSocket。账户 B 不能看到或控制未 grant 的账户 A Session；授予 READ 后只能读，撤销后立即失效。

### 通过标准

- 四个 viewport/account 组合全部通过，无裁切导致的不可操作控件。
- 跨账户授权、撤销和越权负测符合 ACL；刷新后身份与 Session 不串线。
- OC 数据库与日志中没有 transcript、terminal bytes、文件正文。

### 回滚

关闭 canary 用户的 Workbench flag；不影响 Omnigent 原生独立页面和 OC 其他页面。

---

## 8. LIVE-02：Claude Code、Codex、Hermes 真实 Harness

### 前置

- LIVE-01、LIVE-04 已通过；P4、P6 可用。
- 三种 Hand 分别使用其真实登录态；Hermes 指普通人工/Runner Session，不冒充 Resident Hermes。

### 每种 Harness 的 Golden Journey

1. 在指定 Host 创建 session-scoped Agent 和 Session，核对 Host/Harness/AgentSpec/policy/bundle digest。
2. 真实模型产生可识别但不含敏感正文的结果；收据只保存结果 digest、usage 和引用。
3. 覆盖 create、resume、steer、interrupt、approval/clarify、terminal mapping。
4. 从 Cockpit PC/手机进入同一 Session 观察和 steer。
5. Agent 通过 OC MCP 读取 Project 上下文并提交一个 scoped 业务动作；证明 OC App 仍是业务大脑。
6. 完成后 archive/release，确认 Omnigent 保存运行真相、OC 只保存 binding/业务结果摘要。

### 通过标准

- Claude Code、Codex、Hermes 三份独立 model-backed receipt 全部通过。
- Session 的实时状态、transcript、terminal、files/usage 真相在 Omnigent；OC 无第二份 live truth。
- Resident Hermes 的 Home、cron、IM/webhook、Action Chat 和原进程均未被改变。

### 回滚

interrupt/archive canary Sessions，撤销 canary grants；不要清理 Hand Home 或退出用户现有登录。

---

## 9. LIVE-06：大 Inventory 与 Activity Shadow

### 前置

- LIVE-01、LIVE-04 已通过。
- 准备有代表性的 Host/Harness/Session 数量及 linked/unlinked Host，先定义容量和延迟预算。

### 执行

1. 在受控环境生成或导入大 inventory，覆盖分页、gone、offline、unknown、权限过滤和 Provider 超时。
2. 设置 `OC_RUNTIME_INVENTORY_SOURCE=shadow`；用户读面仍使用 Activity，后台只产生结构化 diff。
3. 逐项比较 linked Host 的 availability、Harness readiness、Session 状态与旧 Activity/Hand/Machine 投影。
4. 证明 unlinked Host 不被自动收养，Provider 不可达时不会以陈旧 Activity 冒充在线。
5. 记录 p50/p95/p99、页数、对象数、错误率和恢复时间；不得把 unbounded list 加入页面或心跳路径。
6. 用 placement migration 工具先 dry-run；只有 `unmapped/conflict=0` 才在 canary 数据执行 apply/rollback。

### 通过标准

- 预先声明的容量和延迟预算满足；分页与并发读取有界。
- linked Host shadow 差异已解释，未知值保持 unknown；没有双写 Session truth。
- placement apply 和 rollback 均通过 revision CAS，无半迁移。

### 回滚

立即恢复 `OC_RUNTIME_INVENTORY_SOURCE=activity`，使用 migration rollback export 回退 placement。

---

## 10. LIVE-07：真 Card 故障与 HITL 矩阵

### 前置

- LIVE-02 已通过；P6 是可安全重试的真实 Card。
- 当前 release 的 Runner 有稳定 `runner_id`，preflight 为 `ready=true`。

### 执行矩阵

- 两个 Runner 竞争：只允许一次 claim、一个 managed Session、一次 Card completion。
- create/Host launch 响应丢失：从 CAS/binding 恢复，不重复创建。
- 首消息发送前 crash：保持 `dispatching` fence，不盲目重发。
- 首消息响应丢失：只收养 transcript 中唯一 exact user message；空或歧义时阻断人工处理。
- Server/Host/Runner 分别 restart 或短断：Prefect 从 checkpoint 恢复。
- 至少两轮 HITL，包含 approval 与 clarify；重连后不得丢失、重复回答或错误完成。
- Agent bundle、Role policy、Machine platform、Host/Harness 任一漂移：必须在 launch/first turn 前失败并 interrupt。

### 通过标准

- 所有失败注入均满足“一个 Card、一个业务完成、无重复首消息、无丢失 HITL”。
- Card 状态由 OC/Prefect 业务流程推进；Session 运行状态由 Omnigent 提供，二者不相互冒充。
- 回滚到 `acp-gateway` 后同一 closed Project 可继续执行。

### 回滚

清空 canary Project allow-list，设置 `OC_RUNNER_SESSION_PROVIDER=acp-gateway`，interrupt 未完成的 managed Sessions。

---

## 11. LIVE-09：真实多 Session 编排

### 前置

- LIVE-02、LIVE-07 已通过；`runtime.orchestration.enabled` 只对单一 canary Project 临时开启。
- developer、reviewer、fixer 使用独立 Session；reviewer policy 明确只读。

### 执行

1. Prefect 创建 developer Session 并收集 digest-only outcome。
2. 创建独立 reviewer Session，证明 filesystem/network/shell/write ceiling 没有被放宽。
3. reviewer 拒绝后创建 fixer Session；验证 parent/root runtime refs 与 OC 业务 ledger 顺序一致。
4. 在每个阶段注入一次 Runner kill/restart，验证 checkpoint、CAS、idempotent close 和不重复 Session。
5. 从 Provider 实时 join 非空 usage；OC 只保存汇总和关联，不复制 transcript。
6. 按 retention 执行 archive-release，并验证可恢复窗口；到期后执行 Provider delete 并保留审计摘要。

### 通过标准

- model-backed developer→reviewer→fixer 全链通过，reviewer 确实只读。
- usage 非空且来自目标 Provider；archive-release、恢复和最终删除语义与策略一致。
- kill/restart 不产生重复 step、binding、Session 或 WorkItem completion。

### 回滚

关闭 `runtime.orchestration.enabled`，不影响 M8 单 Session lane；archive 未完成 canary Sessions。

---

## 12. LIVE-05：异机备份与破坏性恢复

### 前置

- P7、P8 已准备；明确恢复目标、RPO/RTO、责任人和停止窗口。
- 只对可销毁/可恢复的演练环境执行，不得把命令指向未确认的生产数据库。

### 执行

1. 按 [`omnigent-runtime-authority.md`](../runbooks/omnigent-runtime-authority.md) 生成 DB+artifact 备份。
2. 把副本复制到异机/异故障域，验证校验和、权限、保留策略和 custody。
3. 先执行 `ops/deploy/omnigent-restore-rehearsal.sh --from <absolute-backup-path>` 的无损 rehearsal。
4. 在授权窗口用 `ops/deploy/omnigent-restore.sh` 做一次真实 destructive restore。
5. 恢复后依次验证 health、Host reconnect、Workbench inventory、Session/artifact 完整性和 workload identity。
6. 记录实际 RPO/RTO，并验证 pre-restore artifact 被移动保留而不是无记录删除。

### 通过标准

- 异机副本可独立校验和恢复；真实恢复后关键对象、artifact 与权限关系完整。
- RPO/RTO 满足预先声明目标；恢复过程和回滚均有 reviewer 签字。

### 回滚

按 runbook 使用 pre-restore backup/artifact 恢复演练环境；若验证失败，禁止升级或切流。

---

## 13. LIVE-08：观察窗口、回滚与 Legacy 裁决

### 前置

- LIVE-01—LIVE-07 全部通过；LIVE-09 若计划随首发启用，也必须先通过。
- 发布负责人已声明观察窗口长度、closed Project、指标阈值和回滚责任人。

### 切流步骤

1. 保持 `OC_RUNTIME_MANAGED_CREATE=disabled`，先安装 release、配置身份、Host link 和 Project placement。
2. 配置稳定 `runner_id`、`OC_RUNNER_SESSION_PROVIDER=omnigent` 与非空
   `OC_RUNNER_OMNIGENT_PROJECTS=<closed allow-list>`。
3. 运行：

```text
oc run canary-preflight --out ~/.oc/verification/omnigent-canary-preflight.json
```

4. 只有 `ready=true` 才把 `OC_RUNTIME_MANAGED_CREATE` 调为 `canary`；不得手改 receipt。
5. 观察 closed Project：重复 Session、重复 Card complete、HITL 丢失、orphan binding、Provider 错误必须为零或低于
   预先声明阈值。
6. 显式演练回滚：切回 `OC_RUNNER_SESSION_PROVIDER=acp-gateway`，证明在目标时间内恢复；随后再回 canary。
7. 分 Project 扩大，直到既定观察窗口证明 legacy lane 调用为零。
8. 只有 reviewer 批准后才允许 `OC_RUNTIME_MANAGED_CREATE=production` 和
   `OC_RUNTIME_INVENTORY_SOURCE=omnigent`。
9. legacy 删除另做独立提交；保留上一 release artifact，删除后再跑全量 gate、Runner restart、GJ01/GJ02。

### 通过标准

- 完整观察窗口内无重复业务副作用、无丢失 HITL、无未知 silent fallback，legacy lane 调用为零。
- 已成功演练一次有时限的真实回滚，并能再次前滚。
- LIVE-01—LIVE-08 的 reviewer 都批准后，才可把 Gate 账本的 `cutover_authorized` 改为 `true`。

### 回滚

未删除 legacy 前：切回 `acp-gateway`、清空 allow-list、关闭 managed create。删除 legacy 后：部署上一 release artifact，
不得在新代码里重新引入无期限双实现。

---

## 14. LIVE-10：Resident Hermes 可选桥接

此项当前不是实现待办，而是上游能力阻塞：固定版本 Omnigent 的 `hermes-native` 会创建 runner-owned tmux 和
per-Session `HERMES_HOME`，不能附着现有 Resident Hermes 进程/Home。因此：

- 不实现假 observer，不创建第二 Resident，不把普通 Hermes Session 标成 Resident。
- 等待 Omnigent 或 Resident 提供公开、只读 bridge，能证明
  `native_session_identity + home_identity + process_identity + observer_only`，且保证 no-spawn/no-copy/no-mutation。
- seam 出现后先写独立 ADR/API，再实现 observer link，最后执行 GJ03：IM/webhook、Schedule、Action Chat、多轮
  continuation、Home/SOUL/native memory 与唯一身份全部不变。
- 普通人工 Hermes Session 仍可进入 Workbench，也可 founder-only `bind-session`；这不等于 Resident 集成。

LIVE-10 不阻断首轮 Runtime Plane，但若未来实现，任一 GJ03 回归都必须立即移除 bridge 并保留现有 Resident adapter。

---

## 15. 完成后的账本更新

每完成一个 Gate：

1. reviewer 确认环境、身份和证据满足本文要求。
2. 把收据的受控引用和 SHA-256 加入 Gate 账本，不把敏感附件提交 Git。
3. 将对应 `LIVE-xx.status` 从 `pending` 改为 `passed`；失败或缺条件保持原状态。
4. 执行：

```text
PYTHONPATH=. python tools/verification/check_omnigent_completion_matrix.py
```

5. LIVE-01—LIVE-08 全部 passed、回滚演练完成且 reviewer 批准后，才能把
   `cutover_authorized` 改为 `true`。LIVE-09 只决定多 Session 编排是否可开启；LIVE-10 保持可选。

最终交付应包括 Gate 账本、脱敏主收据、附件 digest、观察期报告、回滚计时和发布/回退版本号。没有这些证据，
即使代码和组件测试全绿，也仍是“已实现、未放行”。
