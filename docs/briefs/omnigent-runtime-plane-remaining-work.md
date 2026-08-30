# Omnigent × OC：剩余工作与实机放行手册

> 状态：截至 2026-08-30，Omnigent 最小真实链路和 Cockpit Workbench 公网入口已通过；
> 生产 Task Automation 全链路仍保持 fail-closed。权威状态见
> [`omnigent-runtime-plane-gates.json`](../evidence/omnigent-runtime-plane-gates.json)。

## 1. 当前架构边界

本文已按 `master@0bc1b869` 的 fresh-cut 重写。新工作链只保留 ADR 0126 的四个事实边界：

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

脱敏实机收据见
[`omnigent-pi-hy3-real-chain-2026-08-30.json`](../evidence/omnigent-pi-hy3-real-chain-2026-08-30.json)，
日常操作见
[`omnigent-pi-hy3-operations.md`](../runbooks/omnigent-pi-hy3-operations.md)。

## 3. 仍需完成的门禁

| ID | 状态 | 剩余工作 | 通过条件 |
|---|---|---|---|
| AUTO-01 | pending | 专用 Omnigent workload token、`OC_AUTOMATION_PROJECTS`和逻辑 placement | 一个真实 automatic Kanboard Task 经 Prefect 创建指定 Pi Hand Session，有 HY3 usage，最终只完成一次 Task |
| HOST-01 | pending | 双 Host 断网、重连、repair 和撤销矩阵 | 两地均无孤儿 Session、无重复执行，撤销后不能重连 |
| UI-01 | pending | 两个真实浏览器账户的桌面与 390px 流程 | chat、approval/HITL、terminal、files 和 diff 都通过，非 owner 不能读 Session |
| BACKUP-01 | pending | 异机备份 custody 和授权破坏性恢复 | 新 DB/artifact 恢复后校验一致，旧环境可回滚 |
| PERF-01 | pending | Workbench 冷启动与大 inventory | 预先登记性能预算；当前 390px 匿名冷访问约 23 秒，110/113 资源命中北京缓存 |

只有上表全部通过并完成 reviewer 签字，才能将账本的 `cutover_authorized` 改为
`true`。当前最小链路可供人工使用，但 automatic Task 生产扫描仍应保持关闭。

## 4. 下一条真实链的唯一顺序

1. 为 `oc-work-automation` 签发独立、最小权限、可撤销的 Omnigent token，写入
   `OC_OMNIGENT_API_TOKEN_FILE`；不复用管理员 cookie。
2. 将两台 Host 的逻辑 selector 映射放入 `OC_AUTOMATION_PLACEMENTS_JSON`；Kanboard Task 只存
   selector 和 registered Agent ref，不存绝对路径或 token。
3. 只对一个可回滚 canary Project 设置 `OC_AUTOMATION_PROJECTS`，然后按
   [`omnigent-runtime-authority.md`](../runbooks/omnigent-runtime-authority.md) 启动 `work-v1` profile。
4. 创建一个 automatic Ready Task，指向已注册的 `oc_pi_hy3_operator`；核对 Kanboard
   Task、Prefect Flow Run、`task_session_binding`、`automation_attempt_binding`和 Omnigent usage。
5. 失败时只通过 Kanboard revision 重试，不手改 Prefect DB、不复制 Session、不恢复旧 Runner API。

## 5. 安全与回滚不变量

- HY3 key 只在 Host 私有 Omnigent provider/keychain 中；Agent bundle、Git、Task、prompt 和收据只引用
  `openai-gateway`。
- Server 继续只监听核心机 loopback；公网只暴露北京 443 ingress。
- 入口回滚是清空 Cockpit `OC_OMNIGENT_WORKBENCH_URL` 并移除 Runtime route；不删除 DB、
  artifact、Session 或 Hermes Studio 历史卷。
- `external/`、`oc-runner-home/` 是本地运行状态，不进入本次 Git 提交。
