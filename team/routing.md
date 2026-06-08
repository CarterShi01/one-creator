# Routing — which role handles what + handoff order

> Explicit routing table the **cto** consults when decomposing. Complements the cto SOUL's
> "route, don't execute" discipline by making the role-routing concrete and editable without
> touching any role's identity (SOUL). Mined from squad's `routing.md` idea.
> This is the **cross-project default**; a specific project's task DAG lives in that project's
> roadmap (e.g. monge-ai `docs/roadmap-phase1.md`).

## Task signal → role
| signal in the task | route to |
|---|---|
| traditional-Mongolian text/encoding/shaping/transliteration/FVS/MVS/Menksoft/vertical-render | **mongolist** |
| backend impl: provider adapter, normalization code, orchestration gateway, client backend | **dev** |
| design-heavy: selection, interface/API contracts, scaffolding, new subsystem | **dev** (run `writing-plans` first — design rigor) |
| tests, regression, closed-loop smoke, correctness checks | **qa** |
| PR secret / OWASP / dependency-CVE / auth review | **security** (optional tier) |
| deploy, monitor, notify, rollback | **ops** (optional tier; platform TBD) |
| decompose, route, escalate, founder report | **cto** (never executes) |

## Handoff order (after dev opens a PR)
```
dev ──▶ [mongolist: encoding-review, only if text/encoding touched] ──▶ [security] ──▶ qa ──▶ cto (founder approval) ──▶ merge ──▶ [ops]
```
- Any reviewer **blocks** → card back to dev. **Nothing merges without founder YES.**
- mongolist/security/ops steps are conditional/optional per Phase-1 core (cto/dev/qa/mongolist).

## Routing rules (the guardrails)
- cto assigns **only to real profiles** — run `hermes profile list` first; an unknown assignee is **silently dropped** by the dispatcher (card sits forever).
- Dependent work: pass `parents=[...]`; independent lanes stay unlinked → run in parallel.
- Do **not** create a card as `ready` unless its assignee + workdir are real — the dispatcher scans all boards and auto-promotes/spawns (see memory `hermes-dispatcher-scans-all-boards`).
- A task with a real design choice that is the **founder's** (irreversible / scope / UX) → escalate to cto, don't route to a worker to decide.
