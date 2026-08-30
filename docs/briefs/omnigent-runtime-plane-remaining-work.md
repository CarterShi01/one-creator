# Omnigent × OC：剩余工作与实机放行手册

> 状态：截至 2026-08-30，Omnigent 的五项技术门禁已经全部通过；生产 cutover 仍待
> founder/reviewer 明确授权，automation 继续只扫描隔离 canary Project。权威状态见
> [`omnigent-runtime-plane-gates.json`](../evidence/omnigent-runtime-plane-gates.json)。
>
> **历史执行记录，路由设计已被 ADR 0129 取代。** 2026-08-31 后续产品改造已收敛为独立的 Cockpit
>「运行中心」与「工作台」、ProjectWorkspace、Hand Runner 和统一 Task Session。当前合同与 Gate 见
> [`project-workspace-runner-implementation-plan.md`](project-workspace-runner-implementation-plan.md)；
> 下文 Lane、selector 和 placement env 只解释旧 canary，不得作为新实现依据。

## 1. 当前架构边界

本文已按 `master@ef4d22ac` 的 fresh-cut 校准。新工作链只保留 ADR 0126 的四个事实边界：

| 系统 | 唯一负责 |
|---|---|
| Kanboard | Project Task、状态和 dependency DAG |
| Omnigent | registered Agent（Hand）、Host/Harness、Session、transcript、usage 和 Workbench |
| Prefect | 一次 automatic Task attempt、retry、timeout、pause/resume |
| OC App | Project 鉴权、用例校验和 opaque ref join |

`WorkItem`/`WorkPlan`/`Execution`/自研 `hands/runner` 已被最新 master 删除，不得为了复用旧
Omnigent 实现而恢复。Omnigent 的上游内部 runner 只是 Session 执行细节，不是已删除的 OC Runner。

```text
Browser/Cockpit → studio.enjoyapier.cloud
  → 北京 TLS/WS ingress（只缓存 /assets/）
  → 北京 127.0.0.1:16767 ─reverse SSH→ Omnigent Server（核心机 127.0.0.1:6767）

Omnigent Server（核心机）
  ├─ reverse SSH → Beijing Host   → Pi → openai-gateway → brain-model → Tencent HY3
  └─ reverse SSH → Singapore Host → Pi → openai-gateway → brain-model → Tencent HY3
```

北京只同时承担公网 ingress、静态资源缓存和一台执行 Host；Server、Account、Session
与 API authority 全部留在核心机。API、auth、Session、SSE 和 WS 都不在北京缓存。

## 2. 本次已完成

- 核心 Omnigent Server 固定在 `8ad8c7bd7a81beff577d4a42c6d7d197155a9a7e`，只绑定
  `127.0.0.1:6767`；数据库与 artifact 保持持久化。
- 北京和新加坡 Host 都以非管理身份在线，经持久反向隧道连核心 Server 和 HY3
  gateway；两地均完成真实、有非空 usage 的 Pi/HY3 Session。
- Server 真实 restart 后两台 Host 自动恢复 `online`。北京 bwrap/AppArmor 宿主授权已收口。
- `studio.enjoyapier.cloud` 已通过 DNS、Let's Encrypt、HTTP/2、WebSocket snapshot、Secure
  `__Host-` cookie、双向 CSP 和 owner/non-owner Session ACL 验证。
- Cockpit 已以浏览器直连 iframe 发布，有载入状态、慢连接提示、重试和顶层登录出口。
- Hermes Studio 已从 core 环境装配移除；历史容器已停止且 `restart=no`，数据卷保留用于回滚。
- AUTO-01 已用专用 `sessions` scope device grant 完成：官方 auth file 自动 refresh/轮换通过；
  dependency-gated Kanboard Task 经 Prefect、北京 Pi Hand 和 HY3 完成，重复 dispatch 未产生第二次执行。
- HOST-01、BACKUP-01、UI-01 和 PERF-01 均已通过。两台 Host 完成 grant 撤销/重发恢复；
  备份完成新加坡异机 custody 和隔离恢复；双账户浏览器完成 chat/HITL/terminal/files/diff/ACL；
  公网冷加载、缓存、认证 Session 和隔离 200-Session inventory 全部满足预登记预算。
- 公网边缘已拒绝发起 device grant（404），核心 loopback 仍保留 operator enrollment 路径（200）。

脱敏实机收据见
[`omnigent-pi-hy3-real-chain-2026-08-30.json`](../evidence/omnigent-pi-hy3-real-chain-2026-08-30.json)，
日常操作见
[`omnigent-pi-hy3-operations.md`](../runbooks/omnigent-pi-hy3-operations.md)。

## 3. 门禁结论

| ID | 状态 | 剩余工作 | 通过条件 |
|---|---|---|---|
| AUTO-01 | passed | 专用 Omnigent workload token、`OC_AUTOMATION_PROJECTS`和逻辑 placement | Task 30：Prefect Completed，Pi/HY3 6,820 tokens，1 attempt / 1 binding，重复 dispatch=0 |
| HOST-01 | passed | 双 Host 断网、重连、repair 和撤销矩阵 | 两地旧 grant 撤销后不能重连；换发 `sessions` grant 后恢复，Host 无重复，AUTO-01 仍为 1/1 |
| UI-01 | passed | 两个真实浏览器账户的桌面与 390px 流程 | 北京 chat/HITL/terminal/files/diff 与新加坡移动 chat 通过；非 owner=404 |
| BACKUP-01 | passed | 异机备份 custody 和隔离恢复 | 新 DB 恢复 18 张表，artifact 恢复 34 项；新加坡 custody 校验通过，生产未停机 |
| PERF-01 | passed | Workbench 冷启动与大 inventory | 冷加载 20.883s；113/113 cache HIT；认证 Session 3.321s；200 Session API p95 0.1834s、UI 3.191s |

上表已经全部通过。现在唯一剩余的是 founder/reviewer 对生产扫描范围的显式签字；在此之前
账本的 `cutover_authorized` 保持 `false`，人工 Workbench 与隔离 canary automatic Task 可继续使用，
但 `OC_AUTOMATION_PROJECTS` 不扩大到生产 Project。

## 4. AUTO-01 已执行顺序

1. 为 `oc-work-automation` 签发独立、最小权限、可撤销的 Omnigent device grant，写入官方
   `auth_tokens.json`；不复用管理员 cookie，access/refresh 已通过锁内原子轮换。
2. （历史）当时将两台 Host 的逻辑 selector 放入 `OC_AUTOMATION_PLACEMENTS_JSON`；该机制现已退役，
   由 ProjectWorkspace、Runner 和 HostLink 替代。
3. 只对一个可回滚 canary Project 设置 `OC_AUTOMATION_PROJECTS`，然后按
   [`omnigent-runtime-authority.md`](../runbooks/omnigent-runtime-authority.md) 启动 `work-v1` profile。
4. 创建一个 automatic Ready Task，指向已注册的 `oc_pi_hy3_operator`；核对 Kanboard
   Task、Prefect Flow Run、`task_session_binding`、`automation_attempt_binding`和 Omnigent usage。
5. 重复运行 dispatcher 后 ready=0、dispatched=0；仍为 1 attempt / 1 Session binding。失败恢复规则仍是
   只通过 Kanboard revision 重试，不手改 Prefect DB、不复制 Session、不恢复旧 Runner API。

## 5. 安全与回滚不变量

- HY3 key 只在 Host 私有 Omnigent provider/keychain 中；Agent bundle、Git、Task、prompt 和收据只引用
  `openai-gateway`。
- Server 继续只监听核心机 loopback；公网只暴露北京 443 ingress。
- 入口回滚是清空 Cockpit `OC_OMNIGENT_WORKBENCH_URL` 并移除 Runtime route；不删除 DB、
  artifact、Session 或 Hermes Studio 历史卷。
- `external/`、`oc-runner-home/` 是本地运行状态，不进入本次 Git 提交。
