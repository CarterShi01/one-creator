"""Context 域的**操作接口**(ADR 0103 · ADR 0105)—— 同时是 `context-manager` profile 的定义。

## 为什么读面与写面**都是显式声明**,不是反射出来的

其余六个公民的 manifest 由 `@read` / `@write` 反射派生。context 两样都不行,
而且**不是"还没做",是两处基座今天表达不了**:

### ① 读面:它**不该被反射** —— 不是缺一个旋钮,是另一种读

> ⚠️ **更正我自己在交接槽 025 §3 的判断。** 那次我说「只差一个 `@read(audience=)`
> 就能退回 `@read`」—— 那是**只比了模板元数据、没比内容形状**得出的结论。
> lane-a 照着把 `audience=` 建好了(`10c96de8`),而真正的阻塞不在那儿。

把一次真实的 `repo://` 读拿出来看,provider 产出的 content block 是:

    uri · mimeType · text · annotations{audience, priority, **lastModified**}
                                       · **_meta{one-creator/truncated, bytes}**

反射器的 `_contents` 只有 **`[uri, mimeType, text, annotations]`** 四格。差的三样都承重:

| 差什么 | 为什么承重 |
|---|---|
| **`_meta` 截断披露** | 实测那次读**本身就被截断了**(7375 / 11999 字节)。provider 里那行注释写着「**静默截断会让接收方以为自己读全了**」—— 丢掉它就是制造那个后果 |
| `annotations.lastModified` | 跨时间断判新鲜度的 MCP 原生字段 |
| **每份文件动态算的 `mimeType`** | `_mime()` 按**文件后缀**算(`.md`/`.json`/… 默认 `text/plain`),**不是每模板一个常量**。`@read(mime=)` 是静态的,表达不了 |

再加上 `read()` 还收 `byte_budget` 与 `allowed_project_refs` 两个参数 ——
**context 的读是一种参数化、带预算、按文件定类型、带新鲜度与截断披露的读**,
与 goal/project/team 那种「一个地址一份 JSON」不是同一种东西。

⇒ **结论:不迁。** 继续用 `resources_read` 把 7 个模板**如实声明**在 manifest 里,
provider 留在 `brain-mcp/app/context_resources.py`。
这**不是过渡态**,是这个域的正确形状 —— 别再为它一个个加旋钮
(`mime` → `audience` → `lastModified` → `_meta` → `budget` …),
那条路的终点是把 provider 整个搬进反射器。

### ② 写面:Memory 5 条 + Desk 5 条 mutation 写的是**仓外正文**,没有对应的 Citizen

`memory_unit_open` / `memory_doc_write` / `learn_deposit` / `memory_write` /
`memory_ingest_adr` 全部写 Storage Catalog 管理的中心 Memory/Work Unit Store,
实现全在 `brain-mcp/domains/memory/` 与 `app/` —— 那是**运行期域**。

`@write` 要求 `target` 是本 Manager 拥有的 `Citizen`,而"记忆/Desk 正文"没有、也不该有
一个声明层的 Citizen(ADR 0101 删 `memory/` 顶层的理由就是它没有 as-code 声明源)。
⇒ 用 `extra_mutations` 如实登记 —— 与 team 的 `team_upsert` 门面同一个机制:
**反射看不见的东西,显式登记,而不是让 manifest 少说一条。**

> `memory-body-write-surface` 的归属(留 context 还是归运行期域)是 ADR 0105 §五
> 留下的那一格,**不在本次范围**:本次只把现状如实搬进类,不改归属。

## 所以本类没有任何 `@read` / `@write`

它的职责与 `InfraManager` 相同 —— **拥有三个词表公民**(结构闸③),
让 manifest 能从类反射出 `truth.paths`;其余照实声明。
"""
from domain import Manager
from context.model import Carrier, ContextSlot, HarvestSpecial

# 7 个读模板。Desk 与其余六条一样由 Context 持有 ref 语法,正文归 Storage。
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

# 5 条写**仓外正文**的 mutation —— 反射表达不了(理由见模块 docstring ②),原样登记。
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
                             # 正文的物理位置只由 Storage Catalog 解释；这里登记稳定身份。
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
                         # ★ scheme 的声明源是 core/vocabulary.yaml,不是 citizen.scheme()
                         #   —— 这七个是**读模板的地址空间**,与三个词表公民不是 1:1。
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
