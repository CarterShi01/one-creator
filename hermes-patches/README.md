# hermes-patches

Local patches OC applies to the gitignored upstream checkout `vendor/hermes-agent`
(`/vendor/` is re-cloned, not vendored — so these patches are the **durable, tracked,
upstream-PR-ready** source of truth; re-apply after re-cloning hermes).

Apply / re-apply (from repo root):

```bash
git apply hermes-patches/0001-kanban-handoff-worker.patch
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

**Generic + upstream-able.** Two config keys, both under `kanban`, and a strict **no-op unless the
first is set** — stock Hermes behaviour is unchanged:

```yaml
kanban:
  handoff_worker_cmd: "python /one-creator/brain-mcp/bridge.py"   # the non-LLM bridge to spawn
  handoff_skill: external-bridge                                  # skill that marks a handoff card
```

**Activation (OC).** This patch is applied locally but **INERT** until:
1. `kanban.handoff_worker_cmd` is set (above), pointing at OC's bridge, and
2. the dispatcher is running (`kanban.dispatch_in_gateway: true`).

Safety prerequisite (done): `cc.sh lock` has hard-stashed all headless Claude credentials, so
re-enabling the dispatcher cannot resurrect the `claude -p` (③) ban vector — native workers run
on ① / hermes-native, the bridge is non-LLM, and ② quality work goes to the external hand.

**Status:** written + applied to the local vendor copy; inert until the config above is set.
Marking cards with `external-bridge` (which roles → handoff) belongs to the team-schema work
(ADR 0011/0012).
