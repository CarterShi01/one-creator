---
doc: design
title: "Two-stage Team-aware planning"
status: current
summary: "Planning shortlists Team Profiles by description, inspects candidate structure without activation, then commits an allocated Task DAG and immutable evidence."
canon_ref: modules
last_reconciled: "2026-09-08"
---

# Two-stage Team-aware planning

术语索引：[Application](../glossary.md#application)、[Contexture](../glossary.md#contexture)、
[Hand](../glossary.md#hand)、[Host](../glossary.md#host)、[Object DB](../glossary.md#object-db)、
[Role](../glossary.md#role)、[Task DAG](../glossary.md#task-dag)、[authority](../glossary.md#authority)、
[canon](../glossary.md#canon)、[projection](../glossary.md#projection)。

## Decision

Planning is a Contexture Role workflow performed by the current Agent. There is
no Planning Provider, second Agent SDK, planner service, or planner-owned runtime.
The Agent receives one target Task or intent, its context closure and Project
Goals, then produces a candidate Task DAG whose nodes carry explicit Team
allocation decisions.

The workflow has two capability-discovery phases:

1. **Shortlist:** read only applicable Team Profile routing cards (`name`,
   `description`, `role_ref`) and select candidate Role refs.
2. **Inspect:** call Contexture 0.15 `contexture_inspect(refs)` for those
   candidates. INSPECT returns only the candidates' existing routing cards and
   one level of direct member/uses routing cards. It does not disclose
   instructions, activate a Role, expose Tool execution facets, or invoke a
   Tool. Breadth is a batch of refs; depth is an explicit later INSPECT of refs
   returned by the previous call.

Only the Planning Role is ACTIVE while planning. Candidate Team Profile Roles
must not be opened or invoked. After inspection, the Agent creates the DAG,
asks Work to validate it, and commits only the exact approved digest.

## Allocation

Every proposed Task has one explicit allocation state:

- `assigned`: one or more Profile assignments;
- `unresolved`: no suitable Profile was selected and explicit capability gaps
  explain why;
- `no_team_required`: the Task intentionally needs no Team Profile.

An assignment names a `profile_ref`, a responsibility, and one participation
role: `lead`, `contributor`, or `reviewer`. Alternatives are non-binding Profile
refs retained as planning evidence. The allocation rationale is mandatory.

Manual Tasks may have zero or many assignments. An automatic assigned Task must
have exactly one lead; that lead alone projects to the compatibility `assignee` and
frozen execution Hand. Contributors and reviewers do not create additional
Sessions. An automatic unresolved Task is valid planning output but remains
non-dispatchable. An automatic no-team-required Task may use the Project's
existing default Automation slot. Machine, workspace, Runner, Agent, Host,
Harness, Session and claim/lease facts never enter the Plan.

## Authority and evidence

The Plan proposal is not a business authority. `validate-plan` normalizes the
proposal and computes its digest without writes. `commit-plan` writes the
approved Tasks and native dependency links to Kanboard, which remains the only
current Task/DAG/lifecycle authority.

After a successful commit, Work appends an immutable `PlanCommitReceipt` to the
OC Object DB. It records the canonical approved plan, actor/time, Task key-to-ref
mapping, committed edges, inspection candidate refs supplied in planning
provenance, and the stable plan digest. Tasks carry only their current allocation
projection, dispatchability, allocation digest and receipt ref; they do not
carry a duplicate graph.

Later dependency, allocation and archive mutations append compact change
evidence. These records explain changes but are never replayed to decide Task
readiness or reconstruct current state. Current state always comes from Kanboard.
Historical comparison uses the immutable accepted receipt plus change evidence.

## Workflow

```text
target Task / intent
  -> context closure and Project Goals
  -> applicable Profile descriptions
  -> candidate Role refs
  -> contexture_inspect(candidate refs)
  -> optional deeper inspect of returned child refs
  -> Task DAG + explicit allocations
  -> deterministic validate-plan
  -> preview and approval
  -> idempotent commit-plan
  -> Kanboard native DAG + immutable PlanCommitReceipt
```

## Compatibility

Task `oc_assignee` remains a dispatch compatibility projection. An older
plan input with `assignee` is normalized to one assigned lead. Canonical
plans use schema `oc.task-plan/3` and allocation objects. Existing Tasks without
allocation metadata are read as a synthetic compatibility allocation without
being rewritten until an explicit mutation occurs.

Code anchors: `oc_app/modules/work/application/service.py`,
`oc_app/modules/work/application/receipts.py`, and
`oc_app/modules/work/api/facade.py`.

## Candidate accepted Graph version evidence (2026-11-07)

When Team is explicitly bound to an accepted managed request, Work derives each
assignment's optional `graph_version` from that actual Team DTO. It includes the
coordinates in the normalized plan/digest and durable `oc_allocation_json`;
author-supplied coordinates are comparison evidence only and cannot override the
trusted version. A supplied old or unsupported version makes validation fail.
The compatibility `profile_ref` remains `team/<business-id>`; the returned
managed ref stays in typed version evidence, not in Hand/Runner permissions.
Alternatives and inspection remain non-binding evidence.

Commit recomputes the exact preview; a different version requires a different
reviewed digest. Publishing materials revalidates the saved pin rather than
replacing it. Changing a saved managed allocation requires an explicit new
allocation carrying the reviewed exact coordinates and the current Task CAS
revision; unrelated edits cannot silently upgrade it. Legacy/static normalization
and execution descriptor bytes remain unchanged when version evidence is absent.

This bounded candidate **does not yet support managed worker adoption**. The
existing Provider inventory does not prove installed per-worker graph capability;
automatic admission and TaskSession start/continue refuse managed execution
before Provider effects. Native Journal/SQL qualification is parent-run pending,
not covered by the earlier HTTP receipt. The exact runner is
`docs/verification/devbox-oc-work-version-20261107-run1/runner.py`.
