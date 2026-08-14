# Notebook Authority

Notebook is a first-class federated Markdown/Git Authority. The Vault must be configured explicitly
with an absolute `OC_NOTEBOOK_DIR`; the repository's `notebook/` directory contains Python source and
is never a content fallback.

Public boundaries:

- `notebook/api.py`: construct the manager from the explicit federation endpoint;
- `notebook/resources.py`: stable `notebook://{path}` reads, with bodies fetched only on demand;
- `notebook/manager.py`: bounded metadata list/search/read and append-only capture;
- `notebook_capture`: the mutation contract; callers cannot supply a destination path;
- Cockpit snapshot: metadata index only, never Vault bodies.

`notebook-gardener`, `notebook-synthesizer`, and `notebook-editor` are Team-wide Notebook capabilities
(`project: "*"`). The former `project://notebook-manager` is an archived historical tombstone; it is
not a Board, navigation item, Area/Goal project binding, or WorkItem routing target.

Container composition mounts this source directory at `/one-creator/notebook` and the separately
configured Vault at `/notebook`. Do not collapse those two mounts.

Validation:

```bash
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_notebook.py
python3 domain/ops/validate_domains.py
```

<!-- design-ref: storage-authority-refactor -->

Architecture and current-state boundaries are documented in
[`docs/design/storage-authority-refactor.md`](../docs/design/storage-authority-refactor.md).
