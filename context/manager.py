"""Context 域的**操作接口**(ADR 0103 · ADR 0105)—— 同时是 `context-manager` profile 的定义。

## 为什么读面与写面**都是显式声明**,不是反射出来的

其余六个公民的 manifest 由 `@read` / `@write` 反射派生。context 两样都不行,
而且**不是"还没做",是两处基座今天表达不了**:

### ① 读面:反射器写死 `mimeType: "application/json"`

`citizen_reflect` 的 `resource_templates` / `resource_list` / `_contents` 三处都硬编码
`application/json`。而 context 的 6 个读模板是:

    repo:// work:// memory://global memory://project runlog://   → text/markdown
    artifact://                                                   → application/vnd.one-creator.artifact+json

**把它们改成 `@read` 会把 6 个 mimeType 全部悄悄改掉** —— MCP 客户端是按 mimeType
决定怎么解析载荷的,那不是装饰性差异。所以读模板**原样声明**在 `resources_read` 里,
等基座长出「`@read` 能带 mimeType」再迁。`citizen_reflect.py` 是 Lane A 的独占面,
已在交接槽提需求(023)。

### ② 写面:5 条 mutation 写的是**仓外正文**,没有对应的 Citizen

`memory_unit_open` / `memory_doc_write` / `learn_deposit` / `memory_write` /
`memory_ingest_adr` 全部写 `$OC_MEMORY_ROOT`(中心 Memory 空间,**在仓外、由环境变量定位**),
实现全在 `brain-mcp/domains/memory/` 与 `app/` —— 那是**运行期域**。

`@write` 要求 `target` 是本 Manager 拥有的 `Citizen`,而"记忆正文"没有、也不该有
一个声明层的 Citizen(ADR 0101 删 `memory/` 顶层的理由就是它没有 as-code 声明源)。
⇒ 用 `extra_mutations` 如实登记 —— 与 team 的 `team_upsert` 门面同一个机制:
**反射看不见的东西,显式登记,而不是让 manifest 少说一条。**

> `memory-body-write-surface` 的归属(留 context 还是归运行期域)是 ADR 0105 §五
> 留下的那一格,**不在本次范围**:本次只把现状如实搬进类,不改归属。

## 所以本类今天没有任何 `@read` / `@write`

它的职责与 `InfraManager` 相同 —— **拥有三个词表公民**(结构闸③),
让 manifest 能从类反射出 `truth.paths`;其余照实声明。
"""
from domain import Manager
from context.model import Carrier, ContextSlot, HarvestSpecial

# 6 个读模板 —— **原样搬自 `domain.yaml`,一个字段没改**(理由见模块 docstring ①)。
_READ_TEMPLATES = [
    {"name": "project-document", "uriTemplate": "repo://{project}/{path}",
     "title": "项目文档(tier 1 与 tier 2 的全部 form:doc 条目)",
     "mimeType": "text/markdown",
     "annotations": {"audience": ["user", "assistant"], "priority": 0.8},
     # ⚠️ 行尾那个空格是**承重的**:原文用 YAML 折叠标量 `>-`,它在换行处插一个空格。
     #    漏掉就是一处静默的描述漂移(对等性证明 #4 会抓到)。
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
]

_MEMORY_VALIDATE = ["PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_memory.py"]
_CENTER_VALIDATE = ["PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_memory_center.py"]

# 5 条写**仓外正文**的 mutation —— 反射表达不了(理由见模块 docstring ②),原样登记。
_MEMORY_MUTATIONS = [
    {"name": "memory_unit_open", "kind": "create-unit", "writes": ["$OC_MEMORY_ROOT"],
     "forbidden_fields": [], "approval": "writer-has-workitem-scope",
     "tool": "memory_unit_open",
     "api_binding": "brain-mcp/domains/memory/memory_api.py",
     "implemented_by": "brain-mcp/domains/memory/memory_api.py",
     "command_exposure": "l3", "validate_after": _CENTER_VALIDATE, "status": "implemented"},
    {"name": "memory_doc_write", "kind": "upsert-document", "writes": ["$OC_MEMORY_ROOT"],
     "forbidden_fields": [], "approval": "writer-has-workitem-scope",
     "tool": "memory_doc_write",
     "api_binding": "brain-mcp/domains/memory/memory_api.py",
     "implemented_by": "brain-mcp/domains/memory/memory_api.py",
     "command_exposure": "l3", "validate_after": _CENTER_VALIDATE, "status": "implemented"},
    {"name": "learn_deposit", "kind": "append-note", "writes": ["$OC_MEMORY_ROOT"],
     "forbidden_fields": [], "approval": "writer-has-workitem-scope",
     "tool": "learn_deposit",
     "api_binding": "brain-mcp/app/learn_api.py",
     "implemented_by": "brain-mcp/app/learn_api.py",
     "command_exposure": "l3",
     "validate_after": ["PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_reflux.py"]
                       + _MEMORY_VALIDATE,
     "status": "implemented"},
    {"name": "memory_write", "kind": "append-note", "writes": ["$OC_MEMORY_ROOT"],
     "forbidden_fields": [], "approval": "explicit-human-confirmation",
     "tool": "memory_write",
     "api_binding": "brain-mcp/app/cockpit_api.py",
     "implemented_by": "brain-mcp/app/cockpit_api.py",
     "command_exposure": "l3", "validate_after": _MEMORY_VALIDATE, "status": "implemented",
     "note": ("座舱兼容面;项目与 global-notes 均已写入中心 Memory 根,"
              "不再写旧 projects/<slug>/memory.md。")},
    {"name": "memory_ingest_adr", "kind": "append-index", "writes": ["$OC_MEMORY_ROOT"],
     "forbidden_fields": [], "approval": "explicit-human-confirmation",
     "tool": "memory_ingest_adr",
     "api_binding": "brain-mcp/app/cockpit_api.py",
     "implemented_by": "brain-mcp/app/cockpit_api.py",
     "command_exposure": "l3", "validate_after": _MEMORY_VALIDATE, "status": "implemented"},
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
                             # 正文的落盘处 —— 自 memory/domain.yaml 迁入(ADR 0101)。
                             # 在仓外、由环境变量定位,没有也不该有声明层的 Citizen。
                             "$OC_MEMORY_ROOT",
                             "$HERMES_HOME/memories/MEMORY.md",
                             "$HERMES_HOME/memories/USER.md",
                         ],
                         "public_read_boundary": "context/api.py",
                         "owns": ["ref-syntax", "carrier-lifecycle", "harvest-destinations",
                                  "context-budget-slots", "memory-body-write-surface"],
                         "does_not_own": ["repo document bodies", "artifact bodies",
                                          "user profile", "hand session transcripts"],
                         # ★ scheme 的声明源是 core/vocabulary.yaml,不是 citizen.scheme()
                         #   —— 这六个是**读模板的地址空间**,与三个词表公民不是 1:1。
                         "refs_schemes": ["repo", "work", "memory", "runlog",
                                          "artifact", "context"],
                         "providers": ["brain-mcp/app/context_resources.py"],
                         "api_bindings": ["brain-mcp/app/context_resources_api.py"],
                         "mutation_api_binding": "brain-mcp/app/cockpit_api.py",
                         "resources_read": _READ_TEMPLATES,
                         "disclosure_l2": ["repo://{project}/{path}",
                                           "work://{project}/{path}",
                                           "memory://project/{project}",
                                           "artifact://{workitem}/{artifact}"],
                         "extra_mutations": _MEMORY_MUTATIONS,
                         "hand": "hermes",
                         "skills": ["context-governance"],
                         "tasks": ["review", "propose", "validate", "materialize"],
                         "manager_note": ("Context 管 ref/registry/lifecycle,"
                                          "不拥有 repo/work/memory/artifact 正文本身。"),
                         "ops": {
                             "validate": [
                                 "python3 context/ops/validate_carriers.py",
                                 "python3 context/ops/validate_carriers.py --carriers --scheme-registration",
                                 "python3 context/documents/ops/validate-adr.py",
                                 "python3 context/materialize/compile/carriers.py --check",
                             ],
                             "materialize": [
                                 "python3 context/documents/ops/gen-design-index.py docs/design",
                                 "python3 context/documents/ops/gen-adr-index.py docs/adr",
                                 "python3 context/materialize/compile/carriers.py",
                             ],
                         },
                     }):
    """OC 的横切上下文协议域:载体登记、ref 语法、收割去向与常驻预算槽。

    【交付物】carrier/slot 声明变更 + `validate_carriers.py` 的校验报告
    【不做】改 repo/work/memory/artifact 的**正文** —— 那些归各自的所有者
    """
