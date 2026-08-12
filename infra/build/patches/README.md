# infra/build/patches(原 hermes-patches)

Local patches OC applies to the gitignored upstream checkout `vendor/hermes-agent`
(`/vendor/` is re-cloned, not vendored — so these patches are the **durable, tracked,
upstream-PR-ready** source of truth; re-apply after re-cloning hermes).

Apply / re-apply (from repo root):

```bash
git apply --unidiff-zero --directory=vendor/hermes-agent infra/build/patches/*.patch
```

`infra/infra-ops/up.sh` performs the same operation idempotently before building and
fails closed when the pinned vendor has drifted. A skipped patch must never produce an
apparently successful image.

---

## Hermes Kanban overlays ⛔ 已全部退役

它给 kanban dispatcher 的 `_default_spawn` 加过一个 *handoff worker* 钩子:
`assignee ∈ handoff_roles` 或卡带 `handoff_skill` 时,起一个**非 LLM 占位进程**
(OC 这边是 `brain-mcp/offline/dispatch/bridge.py`)替人驱动的外部手代持 Hermes 的 run ——
复用整条原生 worker 生命周期(claim / run-id / heartbeat / crash-detect / SIGKILL-cancel /
completion / notifier),而不是另开一条平行执行路径。

**为什么删。** 那整层是 **Hermes worker 生命周期的 shim**,而 ADR 0110 把看板 authority
从 Hermes 换成 Backlog + `oc.db` 之后,它的每一条职责都已在别处重建:

    claim / run-id      → `work_lease.acquire` / `verify`
    heartbeat / reclaim → 租约 TTL + 过期淘汰
    手的 done/blocked   → `oc.db` 的 OUTBOX(`run_outbox`)
    complete 的守卫     → `work_lease.verify`(迟到的 complete 在那里被拒)

外部手因此从**推**(dispatcher 起进程代持)改成**拉**(`/work` 领租约),
中间那个占位进程没有存在理由了。详见 `docs/design/execution-model.md` §2.b。

**运行时残留(无害)**:`hermes-home/config.yaml` 里可能还留着 `kanban.handoff_worker_cmd` /
`handoff_roles` / `handoff_skill` 三个键。补丁没了之后上游根本不读它们,
**留着不会有任何行为**;下次动那个文件时顺手删掉即可。

`0001` handoff worker 与 `0002` native decompose routing-scope 均已删除。前者曾让
Hermes dispatcher 代持外部 Hand run；后者曾向 Hermes profile 下发
`kanban.routing_scope`。两者都依赖 Hermes 的 Card/DAG authority，与当前
Brain Execution + Backlog 单一 authority 冲突。

当前 Runner 使用两个小型 Hermes Agent overlay，按文件名顺序应用：

- `0001-api-server-run-interactions.patch`：让 `/v1/runs` 的工具集请求只能在
  `api_server` 平台上限内缩窄，并补齐原生 approval/clarify、steer 与同 agent
  follow-up queue 的 HTTP 适配。
- `0002-api-server-per-run-workspaces.patch`：拒绝 Gateway 不可见的 workspace，
  并把每次执行的受管 worktree 同时绑定给 terminal、file tools 与路径提示器。

两者只扩展 Hermes 的 Resident Agent Provider 身份，不重开 Kanban/dispatcher/
bridge，也不绕过 Brain 业务写入门。补丁基于 `0001` → `0002` 的顺序生成；
`infra/infra-ops/up.sh` 会按 glob 的词法顺序幂等应用。
