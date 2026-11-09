# Project Tree Cutover Runbook

This runbook replaces Area, Goal, and Memory as independent content authorities
with one nested Project/Resource tree. It is an explicit operator migration;
application startup never applies it.

## Preconditions

- The release containing `project.v2` is staged but the old application is
  still serving traffic.
- `OC_STORAGE_ROOT` and all `OC_OPENVIKING_*` variables identify the same
  production instance used by OC App.
- Authorization authority is active. The plan must report no blockers.
- A SQLite backup and an OpenViking recovery pack have completed and their
  receipts are outside the mutable instance root.

The migration is resumable and preserves the legacy Area, Goal,
`project_member`, Goal Context, and Memory sources as rollback evidence. It
never overwrites a Resource whose content differs from its planned target.

## 1. Upgrade schema and inspect current state

```bash
.venv/bin/python -m oc_app.hosts.cli.storage_sql upgrade
.venv/bin/python -m oc_app.hosts.cli.storage_sql check
.venv/bin/python -m oc_app.hosts.cli.project_tree_cutover status --tenant-id oc
```

Expected initial state is `not-applied`. Stop if Authorization is not `active`.

## 2. Plan and review

```bash
.venv/bin/python -m oc_app.hosts.cli.project_tree_cutover plan --tenant-id oc \
  > /tmp/project-tree-plan.json
```

Review all counts and require an empty `blockers` array. In particular:

- `projects_after` includes every existing Project plus converted Areas,
  Goals, and the global Memory Project when global Memory exists;
- `resources` includes every generated overview and copied source file;
- `legacy_project_documents`, `legacy_project_memory`, and
  `legacy_task_resources` account for every byte copied from the former Desk
  and Memory branches into `content/projects/{project}/...`;
- `access_projects` and `access_memberships` are non-zero when legacy Area or
  Goal rows exist and Authorization is active;
- the digest remains identical when `plan` is run a second time.

Record the exact `approved_digest` in the change ticket.

## 3. Apply the reviewed plan

Quiesce OC App writers, then run:

```bash
.venv/bin/python -m oc_app.hosts.cli.project_tree_cutover apply --tenant-id oc \
  --approved-digest '<reviewed digest>'
```

If the source changed after review, apply fails and a new plan must be
reviewed. If a process interruption occurs, rerun `plan`; exact prior writes
are accepted while divergent writes remain blockers.

## 4. Verify before switching UI/runtime reads

```bash
.venv/bin/python -m oc_app.hosts.cli.project_tree_cutover verify --tenant-id oc
.venv/bin/python -m oc_app.hosts.cli.project_tree_cutover status --tenant-id oc
```

Verification must return `equivalent`. It checks Project metadata, copied
Resources, the activation marker, Project scopes, and memberships.

## 5. Deploy and smoke test

Deploy OC App and the web build (served by Edge; it calls OC App `/v1`
directly), then verify with authenticated requests:

- Project list contains former Areas and Goals with their tags and hierarchy;
- each migrated overview and Goal Context file is readable as a Project
  Resource;
- global Memory is readable below the `memory` Project only by the intended
  owner audience;
- Project Resource create, append, read, list, semantic search, and ADR ingest
  work;
- Task Context is readable through its canonical Project Resource ref;
- Notebook remains available and unchanged;
- top-level Space navigation is Project, Team, Work, Architecture.

Keep legacy tables and content branches through at least one verified release.
Rollback switches runtime/UI reads back to the previous release; it does not
delete the additive Project rows or Resources. Restore from the reviewed
backups only if source authorities themselves were damaged.
