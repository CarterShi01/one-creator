# Work automation runtime

## OC storage lifecycle（local-implemented / production-blocked）

本 worker 使用 [OC bootstrap](../../oc_app/bootstrap/storage.py) 的单一 SQL factory/UoW，
启动只 check，不自动 init/upgrade/import。要求 Python >=3.12、SQLite setconfig/NO_CKPT_ON_CLOSE；
镜像仍基于 3.12，补实际 Catalog 依赖 jsonschema；未构建/部署或替 provider 改版本。
上线前按[最终顺序](../../docs/evidence/oc-owned-storage-final-status-2026-09-10.md)完成备份、旧写者冻结、
显式 schema、owner/file activation、Catalog scope 与只读检查，再定向启动同代 worker。
不要把下列历史 admission 命令当 schema 初始化，不能以全栈 clean-rebuild 替代定向窗口。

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
