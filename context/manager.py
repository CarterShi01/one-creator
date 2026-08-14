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

So this class carries no `@read` / `@write`. Its job is to own the three
vocabulary citizens, so the manifest can reflect `truth.paths` from the class;
everything else is declared as it is.
"""
from domain import Manager
from context.model import Carrier, ContextSlot, HarvestSpecial

# Four compatibility templates remain until the P14 consumer cutover. Memory,
# Desk, and Notebook declare and serve their own stable Resources.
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
                         ],
                         "public_read_boundary": "context/api.py",
                         "owns": ["ref-syntax", "carrier-lifecycle", "harvest-destinations",
                                  "context-budget-slots"],
                         "does_not_own": ["repo document bodies", "artifact bodies",
                                          "user profile", "hand session transcripts"],
                         # Schemes are declared in core/vocabulary.yaml, not derived
                         #   from citizen.scheme(): these seven are the read
                         #   templates' address space and are not 1:1 with the three
                         #   vocabulary citizens.
                         "refs_schemes": ["repo", "work", "runlog",
                                          "artifact", "context"],
                         "providers": ["brain-mcp/app/context_resources.py"],
                         "api_bindings": ["brain-mcp/app/context_resources_api.py"],
                         "mutation_api_binding": "brain-mcp/app/cockpit_api.py",
                         "resources_read": _READ_TEMPLATES,
                         "disclosure_l2": ["repo://{project}/{path}",
                                           "work://{project}/{path}",
                                           "artifact://{workitem}/{artifact}"],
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
