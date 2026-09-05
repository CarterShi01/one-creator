# `hermes/patches/agent/`

Local patches OC applies to the locked Hermes Agent source. The clean checkout stays
at `vendor/hermes-agent`; `ops/source_manager.py` applies patches to a content-addressed
build source under `.gen/build-sources/`. These patches are the **durable, tracked,
upstream-PR-ready** source of truth.

Prepare and validate the exact build source (from repo root):

```bash
python3 ops/source_manager.py prepare --environment core
```

`ops/deploy/up.sh` invokes the same operation before building. A checkout mismatch,
dirty source or patch failure is fatal; deployment never mutates or silently accepts
an arbitrary vendor working tree.

---

## Hermes Kanban overlays ⛔ 已全部退役

它给 kanban dispatcher 的 `_default_spawn` 加过一个 *handoff worker* 钩子:
`assignee ∈ handoff_roles` 或卡带 `handoff_skill` 时,起一个**非 LLM 占位进程**
(OC 这边由 OC App Agent Run 与 WorkExecution 域协作)替人驱动的外部手代持 Hermes 的 run ——
复用整条原生 worker 生命周期(claim / run-id / heartbeat / crash-detect / SIGKILL-cancel /
completion / notifier),而不是另开一条平行执行路径。

**为什么删。** 那整层是 **Hermes worker 生命周期的 shim**,而 ADR 0110 把看板 authority
从 Hermes 换成 Backlog + `oc.db` 之后,它的每一条职责都已在别处重建:

    claim / run-id      → `work_lease.acquire` / `verify`
    heartbeat / reclaim → 租约 TTL + 过期淘汰
    手的 done/blocked   → `oc.db` 的 OUTBOX(`run_outbox`)
    complete 的守卫     → `work_lease.verify`(迟到的 complete 在那里被拒)

外部手因此从**推**(dispatcher 起进程代持)改成**拉**(`/work` 领租约),
中间那个占位进程没有存在理由了。详见 `docs/design/20-modules/work.md`。

**运行时残留(无害)**:`hermes-home/config.yaml` 里可能还留着 `kanban.handoff_worker_cmd` /
`handoff_roles` / `handoff_skill` 三个键。补丁没了之后上游根本不读它们,
**留着不会有任何行为**;下次动那个文件时顺手删掉即可。

`0001` handoff worker 与 `0002` native decompose routing-scope 均已删除。前者曾让
Hermes dispatcher 代持外部 Hand run；后者曾向 Hermes profile 下发
`kanban.routing_scope`。两者都依赖 Hermes 的 Card/DAG authority，与当前
Brain Execution + Backlog 单一 authority 冲突。

当前 Runner 保留六枚连续的 Hermes Agent overlay。第一枚
`0001-api-server-run-interactions.patch` 让 `/v1/runs` 的工具集请求只能在
`api_server` 平台上限内缩窄，补齐原生 approval/clarify、steer 与同 agent
follow-up queue 的 HTTP 适配，并拒绝 Gateway 不可见的 workspace，把每次执行的
受管 worktree 同时绑定给 terminal、file tools 与路径提示器。

`0002-api-server-run-metadata.patch` 将有界 JSON metadata 保留在可轮询 run
status 中，使 OC App 重启后仍能恢复 principal/project ownership；metadata
只用于 relay 审计和恢复，不进入模型上下文。

`0003-api-server-session-continuity-replay.patch` 让 `/v1/runs` 在收到显式
native Session id 时从同一 SessionDB 载入历史，并为 run event 分配稳定 cursor、
保留 1024 帧有界重放窗口。SSE 断线不会删除仍在运行的 stream；终态可以按 cursor
补齐，过期 cursor 明确返回冲突而不是静默漏消息。持久 transcript 仍只在 Hermes
SessionDB，event journal 只是进程内的短期 transport buffer。

`0004-api-server-structured-tool-trace.patch` 把 `/v1/runs` 接到 Hermes 已有的
structured tool start/complete callbacks。事件携带稳定 call id、参数、结果、原始
字符数和截断标记；单值最多保留 64 KiB，避免调试 trace 无界占用 replay journal。
旧的 coarse progress callback 只继续传 reasoning，不再重复发送缺少 call id 的
tool 事件。

`0005-api-server-workspace-boundary.patch` 将曾经只存在于共享源码卷中的运行时
安全热修纳入可复现补丁链：在 Agent 构造前绑定 run cwd，将同一目录注册为 file
tools 的硬边界，拒绝逃出受管 workspace 的绝对路径，并为可轮询状态增加单调
cursor。这样部署 `0003`/`0004` 时不会丢失现有的工作区隔离保证。

它只扩展 Hermes 的 Resident Agent Provider 身份，不重开 Kanban/dispatcher/
bridge，也不绕过 Brain 业务写入门。

`0006-mcp2-streamable-http.patch` 修正上游对 MCP HTTP client 的兼容判断：MCP 2.x
只保留 `streamable_http_client`，不能再以已删除的 `streamablehttp_client` 判断整个
HTTP transport 不可用。否则配置正确的远程 MCP 会被静默跳过，资源 Agent 最终拿到
空工具集。
