# workflow.yaml - reusable Hermes Task DAG template

A Workflow is a reusable definition, not a runtime authority. Each trigger creates one business WorkItem, uses its
Hermes root Card as the execution/acceptance anchor, and materializes the template as native Cards and `task_links`.
Task/DAG/Run truth stays entirely in Hermes.

```text
trigger
  -> WorkItem manifest + root triage Card
  -> Hermes decompose_triage_task(root, template children)
  -> dispatcher executes ready Cards
  -> all children complete, then root wakes for coordinator acceptance
```

The YAML is reviewed as code. `workflow_template_id` and `current_step_key` are trace labels only; they are not a
second state machine.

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
| `inputs` | | Default values used by `{{key}}` placeholders. `--set key=value` overrides them. |
| `defaults` | | Step defaults such as `{workspace: scratch}`. |
| `tasks` | yes | Non-empty relative Hermes Card DAG template. |

## Task Fields

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | Unique template step key; copied to `current_step_key`. |
| `role` | yes | Roster role mapped 1:1 to Card `assignee`. |
| `prompt` | yes | Expected output and validation instructions; supports `{{inputs}}`. |
| `title` | | Card title; defaults to `<workflow> - <id>`. |
| `skills` | | Extra skills force-loaded for this Card. Every skill must be declared. |
| `parents` | | Upstream step ids; compiled to native child-index dependencies and then `task_links`. |
| `gate` | | `human` parks the Card in sticky `blocked` until an explicit unblock. |
| `priority` | | Native Card priority. |
| `timeout` | | Native `max_runtime_seconds`. |
| `workspace` | | `scratch` or `worktree`. |

Every Card body is compiled with the current WorkItem ref, Task objective, Role, relevant success criteria,
constraints, `context.root_ref`, and expected output. Templates must not contain absolute Card ids, WorkItem status,
or run state.

## Native Graph Semantics

Hermes `decompose_triage_task` creates the template Cards atomically and makes them dependencies that flow into the
WorkItem root. Parent-free entries become `ready`; dependent steps remain `todo`; sticky human gates remain
`blocked`. After all template and dynamically-created descendants complete, the root becomes `ready` and wakes its
coordinator to judge overall completion.

WorkItem execution/cancel views therefore traverse the dependency closure that can reach the root (`child_id ->
parent_id` during traversal), while stored `task_links` retain their real execution direction.

There is no completed audit anchor and no Workflow checkpoint/state store. The WorkItem root is the audit and
acceptance anchor. Retrying the same `--run-id` resolves to the same deterministic WorkItem and root graph.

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

All triggers call the same command. Scheduling, webhooks, and MCP are adapters, not Workflow runtimes.

```bash
python3 workflows/scripts/workflow.py instantiate workflows/<name>.yaml \
  --project-ref project://<project> --run-id <stable-trigger-id>

hermes cron create --schedule "17 8 * * 1" --no-agent \
  --script "python3 /one-creator/workflows/scripts/workflow.py instantiate /one-creator/workflows/<name>.yaml"
```

`idea_top3_to_workitem.py` is a trigger adapter, not a Workflow runtime: it calls `idea_factory_top3` through
agentgateway, then creates one `project://idea-factory` WorkItem whose root is assigned to cto. cto dynamically
decomposes that root with Hermes. No `nodes:` pipeline or one-child placeholder template is retained.

## Validation

```bash
python3 workflows/scripts/workflow.py validate --all
python3 workflows/scripts/selftest_workflow_workitem.py
```

Hard failures include missing/invalid name or `project_ref`, unknown coordinator/Role/skill, dangling parents,
cycles, and undeclared input placeholders. The CI gate also asserts that no `nodes:` templates or `workflow_v2.py`
remain.
