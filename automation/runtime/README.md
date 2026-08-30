# Work automation runtime

This deployment owns only Prefect scheduling for automatic Kanboard Tasks.
It starts or rejoins Omnigent Sessions through `hands/task_sessions`; it does
not claim Cards, persist a second DAG, or provide the retired OC Runner API.

The resident process reads enabled Projects only from
`ProjectAutomationPolicy` in the OC Object DB. `OC_AUTOMATION_PROJECTS` is no
longer a runtime input. Before cutting an existing deployment over, compare the
old environment list without mutating policy:

```bash
python -m automation.migrate_projects
```

After the referenced Lane exists and has been reviewed, apply explicitly:

```bash
python -m automation.migrate_projects --lane beijing-pi --apply
```
