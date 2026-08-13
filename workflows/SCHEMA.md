# workflow.yaml - reusable WorkItem / Backlog Card DAG template

A Workflow is a reusable definition, not a runtime authority. Each trigger creates one business WorkItem, uses its
Backlog root Card as the execution/acceptance anchor, and materializes the template as Cards and `dependencies`.
Card/DAG truth stays in Backlog; lease/run-event truth stays in `oc.db`.

```text
trigger
  -> WorkItem manifest + root triage Card
  -> shared Backlog graph writer(root, template children)
  -> ready is derived from dependencies; Hands pull leases
  -> all children complete, then root wakes for coordinator acceptance
```

The YAML is reviewed as code. Durable `oc:workflow_step` and `oc:graph_meta` body markers are trace/idempotency
metadata only; they are not a second state machine.

## Top-Level Fields

| Field | Required | Meaning |
|---|---|---|
| `name` | yes | Stable workflow slug. Must equal a valid `workflow://` id; normally matches the file stem. |
| `version` | yes | Template version. Increment when topology or durable intent changes. |
| `project_ref` | yes | Default owning `project://<slug>`. `--project-ref` may override it per instance. |
| `description` | | WorkItem objective and MCP routing description. |
| `coordinator_role` | | Role assigned to the WorkItem root after decomposition; defaults to `cto`. |
| `goal_refs` | | Optional business Goal refs copied into the WorkItem. |
| `success_criteria` | | Business acceptance criteria. A generic whole-graph criterion is used when omitted. |
| `constraints` | | Durable WorkItem constraints. A template/version and input digest are appended automatically. |
| `trigger` | | Trigger metadata only: `cron`, `manual`, or `event`. Scheduling remains external. |
| `automation` | cron/event | `{mode, preferred_hand_refs?, allowed_hand_refs?}` compiled into WorkItem autonomy/execution policy. Cron/event templates must explicitly use `mode-a`. |
| `inputs` | | Default values used by `{{key}}` placeholders. `--set key=value` overrides them. |
| `defaults` | | Step defaults such as `{workspace: scratch}`. |
| `tasks` | yes | Non-empty relative Backlog Card DAG template. |

## Task Fields

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | Unique template step key; persisted in the workflow step marker. |
| `role` | yes | Roster role mapped 1:1 to Card `assignee`. |
| `prompt` | yes | Expected output and validation instructions; supports `{{inputs}}`. |
| `title` | | Card title; defaults to `<workflow> - <id>`. |
| `skills` | | Declared extra-skill intent persisted as graph metadata. Every skill must be declared. |
| `parents` | | Upstream step ids; compiled to Backlog Card dependencies. |
| `gate` | | `human` parks the Card in sticky `blocked` until an explicit unblock. |
| `timeout` | | Trace metadata for an execution adapter; Backlog itself does not enforce it. |
| `workspace` | | `scratch` or `worktree`, persisted as trace metadata. |

Every Card body is compiled with the current WorkItem ref, Task objective, Role, relevant success criteria,
constraints, `context.root_ref`, and expected output. Templates must not contain absolute Card ids, WorkItem status,
or run state.

## Graph Semantics

The shared writer creates every Card as a Backlog draft, promotes the complete batch, fills sibling dependencies,
then makes every new Card a dependency of the WorkItem root. Parent-free entries derive as `ready`; dependent steps
remain `todo`; human gates persist as `Blocked`. After all template and dynamically-created descendants complete,
the root derives as `ready` and wakes its coordinator to judge overall completion.

WorkItem execution/cancel views therefore traverse the root's dependency closure.

There is no completed audit anchor and no Workflow checkpoint/state store. The WorkItem root is the audit and
acceptance anchor. Retrying the same `--run-id` resolves to the same WorkItem; durable step markers recover the same
root graph. A partial marked graph fails closed rather than creating duplicates.

## Shapes

```yaml
# Linear
project_ref: project://one-creator
tasks:
  - {id: research, role: researcher, prompt: "Research {{topic}}"}
  - {id: build, role: dev, prompt: "Build it", parents: [research]}
  - {id: verify, role: qa, prompt: "Verify it", parents: [build]}

# Fan-out / fan-in
tasks:
  - {id: left, role: code-reviewer, prompt: "Review correctness"}
  - {id: right, role: security, prompt: "Review security"}
  - {id: join, role: qa, prompt: "Reconcile findings", parents: [left, right]}
```

## Triggering

All triggers use the same Workflow engine, but they cross the custody boundary differently. Scheduling,
webhooks, and MCP are adapters, not Workflow runtimes.

Local maintenance inside the Brain/Storage authority may instantiate directly:

```bash
python3 workflows/scripts/workflow.py instantiate workflows/<name>.yaml \
  --project-ref project://<project> --run-id <stable-trigger-id>
```

An unattended Hermes no-agent wrapper has no Storage mount. It computes a stable period key and asks Brain:

```bash
python3 workflows/scripts/workflow_trigger.py <name> \
  --run-id "<name>:$(date -u +%G-W%V)"

hermes cron create --schedule "17 8 * * 1" --no-agent \
  --script "<name>.sh"
```

`workflow_trigger.py` calls Brain MCP `work_workflow_start`. Brain accepts only a repository-declared,
validation-clean `mode-a` template, uses the authenticated principal as WorkItem owner, and emits a best-effort
Runner kick after the WorkItem/root graph is durable. The trigger cannot provide a path, board or arbitrary prompt.
A lost kick only delays work until the next normal poll.

`idea_top3_to_workitem.py` is a trigger adapter, not a Workflow runtime: it calls `idea_factory_top3` through
agentgateway, then creates one `project://idea-factory` WorkItem whose root is assigned to cto. cto plans that
bound root through the same Backlog writer. No `nodes:` pipeline or one-child placeholder template is retained.

## Validation

```bash
python3 workflows/scripts/workflow.py validate --all
python3 workflows/scripts/selftest_workflow_workitem.py
python3 workflows/scripts/selftest_workflow_graph.py
python3 workflows/scripts/selftest_workflow_storage_e2e.py  # real CLI when backlog is installed
```

Hard failures include missing/invalid name or `project_ref`, unknown coordinator/Role/skill, dangling parents,
cycles, undeclared input placeholders, cron/event templates without `automation.mode=mode-a`, malformed Hand refs,
and preferred seats outside a non-empty allow-list. The CI gate also asserts that no `nodes:` templates or
`workflow_v2.py` remain.
