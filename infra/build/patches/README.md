# infra/build/patches(原 hermes-patches)

Local patches OC applies to the gitignored upstream checkout `vendor/hermes-agent`
(`/vendor/` is re-cloned, not vendored — so these patches are the **durable, tracked,
upstream-PR-ready** source of truth; re-apply after re-cloning hermes).

Apply / re-apply (from repo root):

```bash
git apply infra/build/patches/*.patch
```

---

## 0001 — kanban handoff worker ⛔ **已删除(2026-08-11)**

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

> 上游 PR 化的建议(见 `docs/research/oc-cc-bridge-mechanism-choice.md`)随之作废 ——
> 我们不再需要这个扩展点。

## 0002 — kanban decompose: scoped routing roster (sub-team / org-tree routing)

**What.** Lets the native kanban decomposer route over a *subset* of installed profiles instead of
the whole flat roster. `_build_roster(allowed=None)` filters to an optional allow-list of profile
names; `decompose_task` resolves that allow-list from the **owning orchestrator's** config
(`kanban.routing_scope`) right after it already resolves `_resolve_orchestrator_profile`. Strict
**no-op unless `kanban.routing_scope` is set** on a profile — stock Hermes lists every profile.

**Why.** `_build_roster()` is upstream-hardcoded to `profiles_mod.list_profiles()` (all profiles,
no scope) — confirmed on upstream `main` (2026-06). At ~100 profiles a single decompose prompt would
list all 100 → token cost + poor 1-of-100 routing accuracy. Upstream's own answer ("restrict
decomposition" → Manual mode + explicit assignees) is exactly OC source ②; this patch additionally
lets the **native** path (source ① webui chat) scope per orchestrator, so an `engineering` leader's
decompose only sees engineering leaves, never `cto`/`gtm`.

**How it's anchored (no recursion risk added).** Scope is a pure function of the card's **owner**:
`task.assignee` (a sub-team orchestrator on a re-triaged sub-goal) else the board orchestrator. No
per-card storage, no propagation, no depth counter — native's existing **triage-gate** already makes
decompose one-shot (only fires on `status == 'triage'`; children are created `todo`; the root flips
`triage → todo`), so it never recurses on its own output. Multi-level only happens via explicit
re-triage, each level scoped to its owner.

**Generic + upstream-able.** Hermes stays semantics-free — it only knows "route within this set of
profile names". The org-tree / `division ~ subtree` semantics live entirely in the team-as-code layer
(OC), which materialises a plain name allow-list into each orchestrator profile's config:

```yaml
# <orchestrator profile>/config.yaml   (OC writes this via gen-profiles from roster_resolver.scoped_roster)
kanban:
  routing_scope: [dev, qa, architect, security, code-reviewer, frontend, devops]   # engineering subtree leaves
```

**OC side.** `team/scripts/gen-profiles.py` writes `kanban.routing_scope` (= `scoped_roster("division ~
<div>")` leaf names) into orchestrator profiles' `config.overrides.yaml`; `validate_roster.py` enforces
the no-cycle invariant (an orchestrator's scope contains only strictly-lower / leaf profiles).

**Status:** written + verified (`git apply --check` + AST parse + mock-logic test:
top-level→leads, sub-card→leaves, unset→full roster). Inert until a profile sets `kanban.routing_scope`.
