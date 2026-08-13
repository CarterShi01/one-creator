"""Operation interface for the Context domain, and the `context-manager` profile
definition.

Both the read and write surfaces are declared explicitly rather than reflected,
because the base cannot express either one — this is the correct shape for this
domain, not a transitional state.

Reads must not be reflected: this is a different kind of read, not a missing
knob. A real `repo://` read produces a content block of

    uri · mimeType · text · annotations{audience, priority, lastModified}
                          · _meta{one-creator/truncated, bytes}

while the reflector's `_contents` has only uri/mimeType/text/annotations. All
three missing pieces load-bear:

  · `_meta` truncation disclosure — reads really are truncated, and a silent
    truncation makes the receiver believe it read everything
  · `annotations.lastModified` — MCP's own freshness field across time gaps
  · a per-file `mimeType`, computed from the file extension rather than one
    constant per template, which a static `@read(mime=)` cannot express

`read()` also takes `byte_budget` and `allowed_project_refs`. So the read here is
parameterized, budgeted, per-file typed, and carries freshness and truncation
disclosure — not the "one address, one JSON" of the other citizens. Adding knobs
one at a time (mime → audience → lastModified → _meta → budget) ends with the
whole provider moved into the reflector.

Writes: the Memory and Desk mutations write bodies outside the repo, with no
corresponding Citizen. `@write` requires a `target` this Manager owns, and memory
or desk body text has no declaration-layer Citizen and should not have one. They
are registered honestly through `extra_mutations` — the same mechanism as a
hand-written façade: what reflection cannot see gets declared, rather than letting
the manifest say one thing less.

So this class carries no `@read` / `@write`. Its job is to own the three
vocabulary citizens, so the manifest can reflect `truth.paths` from the class;
everything else is declared as it is.
"""
from domain import Manager
from context.model import Carrier, ContextSlot, HarvestSpecial

# Seven read templates. As with the others, Context holds Desk's ref syntax while
# the body belongs to Storage.
_READ_TEMPLATES = [
    {"name": "project-document", "uriTemplate": "repo://{project}/{path}",
     "title": "项目文档(tier 1 与 tier 2 的全部 form:doc 条目)",
     "mimeType": "text/markdown",
     "annotations": {"audience": ["user", "assistant"], "priority": 0.8},
     # The trailing space load-bears: the original uses a YAML folded scalar `>-`,
     #    which inserts a space at the fold. Dropping it is a silent description drift.
     "description": ("项目 repo 内的记录:docs/{product,design,adr,research,work}/ 与顶层 docs/*.md。 "
                     "手在本地已 checkout 的项目应直接读文件;本模板是给座舱/Bot/跨项目的手用的。"),
     "visibility": "scoped", "status": "implemented"},
    {"name": "work-unit", "uriTemplate": "work://{project}/{path}",
     "title": "中心化 Context 单元(tier 1 单期正文)",
     "mimeType": "text/markdown",
     "annotations": {"audience": ["user", "assistant"], "priority": 0.85},
     "description": ("中心 Memory 空间里的单期 Context:`work://<project>/<wi_id>-<slug>/<file>`。 "
                     "真相在核心机 `<center>/memory/<project>/<unit>/`;手侧只有可丢弃 cache,不是真相。"),
     "visibility": "scoped", "status": "implemented"},
    {"name": "global-memory", "uriTemplate": "memory://global/{name}",
     "title": "全局记忆(有界精选)",
     "mimeType": "text/markdown",
     "annotations": {"audience": ["assistant"], "priority": 0.9},
     "description": ("MEMORY.md / USER.md / global-notes.md。"
                     "跨项目长期有效的高层事实与用户画像;仅 founder 座舱可读。"),
     "visibility": "founder", "status": "implemented"},
    {"name": "project-memory", "uriTemplate": "memory://project/{project}",
     "title": "项目记忆",
     "mimeType": "text/markdown",
     "annotations": {"audience": ["assistant"], "priority": 0.7},
     "description": ("该项目自己的记忆。`memory://{project}` 是等价简写"
                     "(parser 里兜,不单列模板)。"),
     "visibility": "scoped", "status": "implemented"},
    {"name": "runlog-entry", "uriTemplate": "runlog://{project}/{entry}",
     "title": "运行日志条目",
     "mimeType": "text/markdown",
     "annotations": {"audience": ["assistant"], "priority": 0.3},
     "description": "对话/运行细节。写侧 runlog-export 未建,读侧可用但目前无内容。",
     "visibility": "scoped", "status": "implemented"},
    {"name": "workitem-artifact", "uriTemplate": "artifact://{workitem}/{artifact}",
     "title": "WorkItem 正式交付物",
     "mimeType": "application/vnd.one-creator.artifact+json",
     "annotations": {"audience": ["user", "assistant"], "priority": 0.8},
     "description": ("A2A Artifact。经 WorkItem Artifact Index 定位;"
                     "WorkItem accepted 后不可变。"),
     "visibility": "scoped", "status": "implemented"},
    {"name": "central-desk", "uriTemplate": "desk://{principal}/{path}",
     "title": "Central Desk 文件",
     "mimeType": "application/octet-stream",
     "annotations": {"audience": ["user", "assistant"], "priority": 0.6},
     "description": ("与 Project 无关的 principal 中心文件空间;owner 从认证上下文派生,"
                     "跨 principal 与不存在对象同貌。二进制正文以 base64 envelope 返回。"),
     "visibility": "scoped", "status": "implemented"},
]

_MEMORY_VALIDATE = ["PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_memory.py"]
_CENTER_VALIDATE = ["PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_memory_center.py"]
_PROJECT_MEMORY = "storage://project.memory"
_GLOBAL_MEMORY = "storage://memory.global"
_WORK_UNIT = "storage://work.unit"
_REFLUX = "storage://ledger.reflux"
_DESK = "storage://desk.files"
_PROVIDER_MEMORY = (
    "storage://provider.hermes.home/memories/MEMORY.md",
    "storage://provider.hermes.home/memories/USER.md",
)

# Mutations writing bodies outside the repo. Reflection cannot express them (see
# the module docstring), so they are registered as they are.
_MEMORY_MUTATIONS = [
    {"name": "memory_unit_open", "kind": "create-unit", "writes": [_WORK_UNIT],
     "forbidden_fields": [], "approval": "writer-has-workitem-scope",
     "tool": "memory_unit_open",
     "api_binding": "brain-mcp/domains/memory/memory_api.py",
     "implemented_by": "brain-mcp/domains/memory/memory_api.py",
     "command_exposure": "l3", "validate_after": _CENTER_VALIDATE, "status": "implemented"},
    {"name": "memory_doc_write", "kind": "upsert-document", "writes": [_WORK_UNIT],
     "forbidden_fields": [], "approval": "writer-has-workitem-scope",
     "tool": "memory_doc_write",
     "api_binding": "brain-mcp/domains/memory/memory_api.py",
     "implemented_by": "brain-mcp/domains/memory/memory_api.py",
     "command_exposure": "l3", "validate_after": _CENTER_VALIDATE, "status": "implemented"},
    {"name": "learn_deposit", "kind": "append-note",
     "writes": [_PROJECT_MEMORY, _REFLUX],
     "forbidden_fields": [], "approval": "writer-has-workitem-scope",
     "tool": "learn_deposit",
     "api_binding": "brain-mcp/app/learn_api.py",
     "implemented_by": "brain-mcp/app/learn_api.py",
     "command_exposure": "l3",
     "validate_after": ["PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_reflux.py"]
                       + _MEMORY_VALIDATE,
     "status": "implemented"},
    {"name": "memory_write", "kind": "append-note",
     "writes": [_PROJECT_MEMORY, _GLOBAL_MEMORY],
     "forbidden_fields": [], "approval": "explicit-human-confirmation",
     "tool": "memory_write",
     "api_binding": "brain-mcp/app/cockpit_api.py",
     "implemented_by": "brain-mcp/app/cockpit_api.py",
     "command_exposure": "l3", "validate_after": _MEMORY_VALIDATE, "status": "implemented",
     "note": ("座舱兼容面;项目与 global-notes 均已写入中心 Memory 根,"
              "不再写旧 projects/<slug>/memory.md。")},
    {"name": "memory_ingest_adr", "kind": "append-index", "writes": [_PROJECT_MEMORY],
     "forbidden_fields": [], "approval": "explicit-human-confirmation",
     "tool": "memory_ingest_adr",
     "api_binding": "brain-mcp/app/cockpit_api.py",
     "implemented_by": "brain-mcp/app/cockpit_api.py",
     "command_exposure": "l3", "validate_after": _MEMORY_VALIDATE, "status": "implemented"},
]

_DESK_VALIDATE = ["PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_desk_api.py"]
_DESK_MUTATIONS = [
    {"name": "desk_write", "kind": "upsert-file", "writes": [_DESK],
     "forbidden_fields": ["owner", "principal"], "approval": "authenticated-principal",
     "tool": "desk_write", "api_binding": "brain-mcp/app/desk_api.py",
     "implemented_by": "brain-mcp/app/desk_api.py", "command_exposure": "l3",
     "validate_after": _DESK_VALIDATE, "status": "implemented"},
    {"name": "desk_mkdir", "kind": "create-directory", "writes": [_DESK],
     "forbidden_fields": ["owner", "principal"], "approval": "authenticated-principal",
     "tool": "desk_mkdir", "api_binding": "brain-mcp/app/desk_api.py",
     "implemented_by": "brain-mcp/app/desk_api.py", "command_exposure": "l3",
     "validate_after": _DESK_VALIDATE, "status": "implemented"},
    {"name": "desk_move", "kind": "move-entry", "writes": [_DESK],
     "forbidden_fields": ["owner", "principal"], "approval": "authenticated-principal",
     "tool": "desk_move", "api_binding": "brain-mcp/app/desk_api.py",
     "implemented_by": "brain-mcp/app/desk_api.py", "command_exposure": "l3",
     "validate_after": _DESK_VALIDATE, "status": "implemented"},
    {"name": "desk_trash", "kind": "trash-entry", "writes": [_DESK],
     "forbidden_fields": ["owner", "principal"], "approval": "authenticated-principal",
     "tool": "desk_trash", "api_binding": "brain-mcp/app/desk_api.py",
     "implemented_by": "brain-mcp/app/desk_api.py", "command_exposure": "l3",
     "validate_after": _DESK_VALIDATE, "status": "implemented"},
    {"name": "desk_restore", "kind": "restore-entry", "writes": [_DESK],
     "forbidden_fields": ["owner", "principal"], "approval": "authenticated-principal",
     "tool": "desk_restore", "api_binding": "brain-mcp/app/desk_api.py",
     "implemented_by": "brain-mcp/app/desk_api.py", "command_exposure": "l3",
     "validate_after": _DESK_VALIDATE, "status": "implemented"},
]


class ContextManager(Manager, owns=[Carrier, ContextSlot, HarvestSpecial],
                     profile="context-manager", domain="context",
                     manifest={
                         "title": "Context",
                         "summary": ("文档载体、ref scheme、读模板与生命周期规则的横切协议域。"),
                         "truth_kind": "declaration-yaml",
                         "truth_extra_paths": [
                             "context/domain.yaml",
                             "context/core/*.schema.json",
                             # Only the Storage Catalog interprets a body's physical
                             # location; this registers the stable identity.
                             _PROJECT_MEMORY,
                             _GLOBAL_MEMORY,
                             _WORK_UNIT,
                             _REFLUX,
                             _DESK,
                             *_PROVIDER_MEMORY,
                         ],
                         "public_read_boundary": "context/api.py",
                         "owns": ["ref-syntax", "carrier-lifecycle", "harvest-destinations",
                                  "context-budget-slots", "memory-body-write-surface",
                                  "desk-file-access-surface"],
                         "does_not_own": ["repo document bodies", "artifact bodies",
                                          "user profile", "hand session transcripts"],
                         # Schemes are declared in core/vocabulary.yaml, not derived
                         #   from citizen.scheme(): these seven are the read
                         #   templates' address space and are not 1:1 with the three
                         #   vocabulary citizens.
                         "refs_schemes": ["repo", "work", "memory", "runlog",
                                          "artifact", "desk", "context"],
                         "providers": ["brain-mcp/app/context_resources.py",
                                       "brain-mcp/app/desk_resources.py"],
                         "api_bindings": ["brain-mcp/app/context_resources_api.py"],
                         "mutation_api_binding": "brain-mcp/app/cockpit_api.py",
                         "resources_read": _READ_TEMPLATES,
                         "disclosure_l2": ["repo://{project}/{path}",
                                           "work://{project}/{path}",
                                           "memory://project/{project}",
                                           "desk://{principal}/{path}",
                                           "artifact://{workitem}/{artifact}"],
                         "extra_mutations": _MEMORY_MUTATIONS + _DESK_MUTATIONS,
                         "hand": "hermes",
                         "skills": ["context-governance"],
                         "manager_note": ("Context 管 ref/registry/lifecycle,"
                                          "不拥有 repo/work/memory/artifact 正文本身。"),
                         "ops": {
                             "validate": [
                                 "python3 context/ops/validate_carriers.py",
                                 "python3 context/ops/validate_carriers.py --carriers --scheme-registration",
                                 "python3 project/documents/ops/validate-adr.py",
                                 "python3 context/materialize/compile/carriers.py --check",
                             ],
                             "materialize": [
                                 "python3 project/documents/ops/gen-design-index.py docs/design",
                                 "python3 project/documents/ops/gen-adr-index.py docs/adr",
                                 "python3 context/materialize/compile/carriers.py",
                             ],
                         },
                     }):
    """OC's cross-cutting context protocol domain: carrier registry, ref syntax,
    harvest destinations and resident budget slots.

    Delivers: carrier/slot declaration changes plus the `validate_carriers.py`
    report. Does not touch the *bodies* behind repo/work/memory/artifact — those
    belong to their own owners.
    """
