# Work automation runtime

This deployment owns only Prefect scheduling for automatic Kanboard Tasks.
It starts or rejoins Omnigent Sessions through `hands/task_sessions`; it does
not claim Cards or persist a second DAG. Runner rows are admission/resource
records for the central worker, never extra resident consumers.

The resident process reads enabled Projects only from
`ProjectAutomationPolicy` in the OC Object DB. `OC_AUTOMATION_PROJECTS` is no
longer a runtime input. Before cutting an existing deployment over, compare the
old environment list without mutating policy:

```bash
python -m automation.migrate_projects
```

Apply the Project admission explicitly. Project Workspace and Runner resources
are migrated and verified separately before the policy is enabled:

```bash
python -m automation.migrate_projects --apply
```
