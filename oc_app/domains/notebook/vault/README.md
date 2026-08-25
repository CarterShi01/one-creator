# Archived Notebook migration fixture

> This tracked dataset is retained only as migration evidence. It is **not** the
> runtime Notebook authority and is never selected as a fallback. Runtime content
> is the external Git/Markdown repository named by an absolute `OC_NOTEBOOK_DIR`.
> New application code belongs in `oc_app/modules/notebook`; operational scripts
> belong in `external/notebook/ops`.

Notebook is a first-class federated Markdown/Git Authority. The Vault must be configured explicitly
with an absolute `OC_NOTEBOOK_DIR`; this historical directory is never a content fallback.

Public boundaries:

- `oc_app/modules/notebook/api`: stable module contract;
- `oc_app/modules/notebook/adapters/markdown_git.py`: explicit federation adapter;
- `oc_app/capabilities/notebook/role.py`: Contexture discovery and invocation;
- `notebook_capture`: the mutation contract; callers cannot supply a destination path;
- Cockpit snapshot: metadata index only, never Vault bodies.

`notebook-gardener`, `notebook-synthesizer`, and `notebook-editor` are Team-wide Notebook capabilities
(`project: "*"`). The former `project://notebook-manager` is an archived historical tombstone; it is
not a Board, navigation item, Area/Goal project binding, or WorkItem routing target.

Container composition mounts the separately configured authority at `/notebook`.

Validation:

```bash
uv run python oc_app/tests/check_notebook_adapter.py
uv run python oc_app/tests/check_notebook_domain.py
uv run contexture check
```

<!-- design-ref: storage -->

Architecture and current-state boundaries are documented in
[`docs/design/1-storage/storage.md`](../../../../docs/design/1-storage/storage.md).
