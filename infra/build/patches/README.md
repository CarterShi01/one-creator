# infra/build/patches(原 hermes-patches)

Local patches OC applies to the gitignored upstream checkout `vendor/hermes-agent`
(`/vendor/` is re-cloned, not vendored — so these patches are the **durable, tracked,
upstream-PR-ready** source of truth; re-apply after re-cloning hermes).

Apply / re-apply (from repo root):

```bash
git apply infra/build/patches/0001-kanban-handoff-worker.patch
```

---

## 0001 — kanban handoff worker (external human-in-the-loop execution)

**What.** Adds a generic *handoff worker* hook to the kanban dispatcher's `_default_spawn`
(`hermes_cli/kanban_db.py`): a card flagged for handoff is spawned as a configured external
command instead of an `hermes … chat` LLM worker.

**Why.** It lets an **external, interactive, human-in-the-loop agent** (e.g. an IDE/CLI coding
agent driven by a person) execute a card while reusing Hermes's **entire native worker lifecycle**
— claim, run-id, heartbeat, crash-detect, SIGKILL-cancel, completion, notifier — instead of a
parallel execution/feedback path. The spawned command holds the run open (periodic
`heartbeat_worker`) until the external agent signals completion, then completes the task natively
via `$HERMES_KANBAN_RUN_ID`. (OC's process for this is `brain-mcp/bridge.py`.)

**Generic + upstream-able.** Config keys under `kanban`, and a strict **no-op unless
`handoff_worker_cmd` is set** — stock Hermes behaviour is unchanged. A card routes to the handoff
worker if **its assignee is in `handoff_roles`** (the deterministic source) **OR** it carries
`handoff_skill`:

```yaml
kanban:
  handoff_worker_cmd: "python /one-creator/brain-mcp/bridge.py"   # the non-LLM bridge to spawn
  handoff_roles: [architect, dev, frontend, qa, security, code-reviewer, devops, pm, designer,
                  data, mongolist, content-writer, growth, market-researcher, marketing-lead, seo,
                  social-media, sales, finance, support, researcher]   # roster roles with hand != none
  handoff_skill: discuss                  # ALSO route cards carrying this skill (ADR 0032 议事 v1)
```

> **议事路由(ADR 0032 v1)**:`handoff_skill: discuss` 让 `team_discuss` 建的议事卡(`skills=[discuss]`)
> 在 dispatcher 处匹配 handoff → spawn `handoff_worker_cmd`(bridge)→ bridge 见 `discuss` skill →
> 起 `oc-discuss.py --card-worker`(chair 主持 + panel 真 profile 经 `hermes -p chat` 轮流议事 → 纪要回写卡 result)。
> 纯增量:现有 bridge 卡靠 `handoff_roles`(assignee)路由,不依赖本 skill、不受影响。**`config.yaml` 由 hermes-home
> 版本控制(`.gitignore` 的 `!/config.yaml` 强制跟踪)并 cron 备份到 one-creator-notebook,故 `handoff_skill: discuss`
> 随备份留存;本块是给读补丁者的文档。⚠️ 密钥归 `.env`(被排除),config.yaml 不应放真密钥。**

`handoff_roles` is **derived from the team roster** (every role with `hand != none`, i.e. executed
by an external agentic hand). Regenerate it when `roster.hand` changes:

```bash
python team/scripts/gen-handoff-roles.py
```

**Model implication (OC, current roster).** Every leaf role has `hand: claude-code` (only the
`cto` / `chief-of-staff` orchestrators are `hand: none`), and headless `claude -p` (③) is hard-locked
(`cc.sh lock`). So **all leaf cards route to the human-driven bridge** — Hermes orchestrates
autonomously on ①, but execution is human-in-the-loop in interactive ②. To make some routine work
run autonomously instead, remove those roles from `handoff_roles` and give them an autonomous-① engine.

**Activation (OC).** This patch is applied locally but **INERT** until:
1. `kanban.handoff_worker_cmd` + `handoff_roles` are set (above), and
2. the dispatcher is running (`kanban.dispatch_in_gateway: true`).

Safety prerequisite (done): `cc.sh lock` has hard-stashed all headless Claude credentials, so
re-enabling the dispatcher cannot resurrect the `claude -p` (③) ban vector — native workers run
on ① / hermes-native, the bridge is non-LLM, and ② quality work goes to the external hand.

**Status:** written + applied to the local vendor copy; inert until the config above is set.
Marking cards with `external-bridge` (which roles → handoff) belongs to the team-schema work
(ADR 0011/0012).

---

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
