---
doc: execution-plan
title: "Contexture Node Catalog 与 OC Role Map 演进实施计划"
status: implemented
owner: agent-interface
created: "2026-11-04"
related:
  - ../../vendor/contexture/docs/10-compiled-node-introspection-design.md
  - ../../vendor/contexture/docs/10-compiled-node-introspection-design.zh-CN.md
  - ../design/30-interfaces/mcp-role-map.md
  - ../../tools/architecture/generate_mcp_role_map.py
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# Contexture Node Catalog 与 OC Role Map 演进实施计划

> 实施记录（2026-11-04）：框架与 OC 主链已经落地。本工作区内所有 Panel/Web consumer 在同一迁移窗口
> 完成切换，因此在共同语义逐节点零差异验证后直接退出 v1，没有保留生产 fallback。当前生成物只有
> `current.v2.json`；显式配置路径缺失或任一 outer/inner digest 错误都会 fail closed。本文前半仍保留
> “迁移前基线”和阶段设计，实际文件与验证证据以第 14 节为准。框架、OC、Panel、Cockpit、发布与
> 真实浏览器链路均已完成；整仓统一 receipt 仍会如实报告任务开始前已存在、且本任务刻意不覆盖的 Client
> 与部署生成物差异，详见 14.4。

## 0. 交付裁决

本计划把 One Creator 当前自行遍历 Contexture Python 对象生成
`oc.mcp-role-map/1` 的做法，演进为以下正式链路：

```text
Contexture declaration
        │
        ▼
CompiledApplication / CompiledDisclosureApplication
        │
        ▼
Contexture NodeCatalog
  contexture.node-catalog/v1
        │
        ├── contexture catalog CLI / CI snapshot
        ├── optional Contexture debug service
        └── OC Role Map assembler
                 │
                 ├── Runtime surface catalog
                 ├── Architecture surface catalog + OC source extension
                 └── oc.mcp-role-map/2
                          │
                          ├── Panel API + ETag
                          ├── Architecture UI
                          ├── Team tree join
                          └── generated design document
```

框架下沉的是“获取编译节点 meta 的标准”，不是 OC 的业务图谱，也不是声明存储格式。OC 继续拥有：

- Runtime/Architecture 两个独立 Application 的组合；
- endpoint、server ref、UI label；
- Architecture source/owner/classification；
- Team Profile 的 division、Hand、assignable 等业务投影；
- Cockpit 权限、缓存、页面和治理流程。

Contexture 负责：

- 标准 NodeDescriptor；
- graph relation、visibility、presentation、schema 的统一组装；
- 确定性 JSON 和 digest；
- 进程内 API、CLI 和后续开发者 debug service；
- 中立 schema、fixture、golden 和 conformance。

## 1. 迁移前基线

### 1.1 Contexture 已有能力

当前框架已经分别拥有所需事实：

| 事实 | 当前 owner |
| --- | --- |
| name、description、uses、自有 instructions | `ContextNode` / concrete node |
| ref、parent、children、dependents、binding | `Index` |
| model visibility、presentation、active payload | `Disclosure` |
| runtime/disclosure-only 类型、Prompt/Resource | compiled application |
| agent wire replay、成本和路由诊断 | `contexture.inspection` |

缺失的是把这些事实组合成稳定应用集成合同的公共层。

### 1.2 OC 当前实现

`tools/architecture/generate_mcp_role_map.py` 当前：

1. 分别编译 Runtime 和 Architecture Application；
2. 直接导入 Contexture 内部 `Role` 类型；
3. 手工访问 `node.kind`、`node.instructions`、`node.read_only`；
4. 手工从 `Index` 取 ref、walk、schema；
5. 手工从 `Disclosure` 取 active Role instructions 和 model visibility；
6. 手工递归生成 Role tree；
7. 手工实现 JSON canonicalization 和 SHA-256；
8. 额外从 `NODE_SOURCE_KEYS` 连接 Architecture source cards；
9. 同时生成 Panel JSON 和设计文档。

这套实现目前可用，但属于脆弱的上层复制：框架新增 process、presentation、node 字段或 visibility 语义时，
OC 必须知道并同步修改。

### 1.3 Cockpit 当前消费

Panel：

- 从固定路径加载 `cockpit/panel/resources/role-map/current.v1.json`；
- 在 Node 侧重新计算 digest；
- 通过 `/api/system/role-map` 提供带 ETag 的 JSON；
- 将 Role Map 与 `/v1/team/roster` 连接成 Team tree。

Cockpit Next：

- TypeScript contract 使用递归 `RoleMapRole.roles`；
- Architecture Surface 自行 flatten 递归树；
- Skill 显示 instructions；
- Runtime Tool 显示 `read_only` 和 `input_schema`；
- Architecture Tool 被解释为 disclosure-only；
- Runtime/Architecture 用同一页面切换。

### 1.4 必须保持的行为

迁移不得改变：

- 五个 Runtime MCP gateway 和三个 Architecture MCP gateway；
- discover/inspect/open/invoke payload；
- Runtime 与 Architecture Application 的实例、Index、Telemetry、生命周期隔离；
- Cockpit 现有 Role、Skill、Tool 可见内容；
- source card 的 owner/classification/source 语义；
- Team tree 的 Profile join；
- Panel 的私有缓存与 ETag 行为；
- agent interface gate 对生成物 freshness 的要求。

## 2. 最终架构与责任边界

### 2.1 Framework kernel 保持不变

`ContextNode` 不新增公共 `to_dict()`，不负责完整 meta。它继续只拥有 intrinsic facts。

如实现中需要避免 `NodeCatalog` 对 Role/Skill/Tool 做分散 type switch，可在 concrete node 上增加受限的
内部方法，例如 `_catalog_definition(view)`；该方法只能返回节点自身拥有的 kind-specific 数据，不能读取
parent、ref、binding、selection 或 locale。

### 2.2 新增 graph-level introspection

新增模块建议为：

```text
contexture/introspection.py
```

首批公共类型：

```text
CatalogView
CatalogDetail
MemberDescriptor
RoleDefinition
SkillDefinition
ToolDefinition
NodeDescriptor
ApplicationDescriptor
NodeCatalogSnapshot
NodeMetadataContributor
NodeCatalog
```

该模块可依赖 `core.model`、compiled application protocol、presentation resolution 和 selection view，不能
依赖 MCP SDK transport，也不能引入业务应用。

### 2.3 Compiled Application convenience API

两类 compiled application 增加相同签名：

```python
def catalog(
    self,
    *,
    view: CatalogView | str,
    detail: CatalogDetail | str = CatalogDetail.SUMMARY,
    locale: str | None = None,
        surface_selection: SurfaceSelection | None = None,
    contributors: Iterable[NodeMetadataContributor] = (),
) -> NodeCatalog: ...
```

`surface_selection` 仅在 `view=surface` 合法。非法组合构造期拒绝，不静默退化。

### 2.4 OC extension contributor

Architecture source mapping 通过 OC-owned contributor 进入：

```text
namespace: one-creator/source
value:
  key
  owner
  classification
  source
```

同一 ref 当前可能关联多个 source card，因此 value 采用：

```json
{"items": [{"key": "...", "owner": "...", "classification": "...", "source": "..."}]}
```

Runtime Catalog 默认不装 source contributor，保持当前 Runtime `sources: []` 语义。若后续 Runtime 也需要
authority 来源，另立 OC 设计，不借本次迁移顺便扩大数据。

### 2.5 OC surface envelope

`oc.mcp-role-map/2` 只保留多 Application 聚合和 OC surface 元数据：

```json
{
  "schema": "oc.mcp-role-map/2",
  "content_digest": "sha256:...",
  "surfaces": [
    {
      "id": "runtime",
      "label": "Runtime MCP",
      "server_ref": "mcp-server://oc-app",
      "endpoint": ":8932 /mcp",
      "execution": "runtime",
      "gateway_tools": ["contexture_discover"],
      "prompts": ["do"],
      "catalog": {
        "schema": "contexture.node-catalog/v1",
        "content_digest": "sha256:...",
        "application": {},
        "roots": [],
        "counts": {},
        "nodes": []
      }
    }
  ]
}
```

OC envelope digest 覆盖完整 surfaces，包括内层 catalog digest 字段。内层 Catalog 自身也必须能独立验证。

不把 Contexture Catalog 字段复制到 OC 自定义 Node type；TypeScript 直接定义/生成
`ContextureNodeCatalogV1`，`McpRoleSurface.catalog` 引用它。

## 3. Schema 与版本策略

### 3.1 Contexture schema

实际新增：

```text
vendor/contexture/spec/node-catalog.schema.json
vendor/contexture/spec/node-catalog/fixtures/reference-catalog.json
vendor/contexture/spec/golden/node-catalog.json
```

若 spec 目录已有统一命名约束，实施时按该约束调整文件名，但必须保持 schema/fixture/golden 三类职责。

规范必须定义：

- required/optional 字段；
- summary/definition 的字段合法性；
- runtime/unbound Tool 的互斥关系；
- member slot 枚举；
- view 与 roots/nodes 的关系；
- namespace extension 格式；
- digest canonicalization；
- plane 和 Prompt root 行为；
- surface selection 后孤立 `uses` 的表达规则。

### 3.2 OC schema 迁移

采用双读/双生成窗口，不直接覆盖 v1：

1. 框架 Catalog 实现后，generator 同时生成 v1 和 v2；
2. Panel loader 优先加载 v2，找不到时回退 v1；
3. UI 和 Team tree 切到统一 accessor，不直接依赖递归 shape；
4. E2E、UI contract、production build 全部通过后停止生成 v1；
5. 再删除 v1 contract、fallback 和旧测试。

若一次工作期能够完成所有 consumer 切换并证明没有旧部署读取 artifact，可在同一变更最终删除 v1；但提交
历史仍应保持“先产生 v2，再切 consumer，再清旧路径”的可审查顺序。

## 4. Framework 实施工作流

### F0：冻结契约样例

在写 implementation 前，先用当前 demo graph 写出三份手工审查样例：

1. bound Runtime：Role + Skill + read-only Tool + writing Tool；
2. unbound disclosure-only：Tool 无 schema；
3. process + Prompt root + localized presentation + selected surface。

样例必须明确 authored/effective instructions 的差异和 `members.slot`。

退出条件：schema 能拒绝至少以下错误：unbound Tool 带 schema、unknown slot、重复 ref、summary 假装空
instructions、非法 extension namespace。

### F1：实现 immutable value model

在 `contexture/introspection.py` 实现 frozen/slots dataclasses 和 enum：

- 所有 sequence 在构造期转 tuple；
- extension 在构造期递归验证为 JSON-safe，并复制成 immutable 结构或在 serialization 时深拷贝；
- 标准类型不接受任意额外字段；
- `to_dict()` 只存在于 descriptor/snapshot value objects，不加到业务 Node；
- `to_json()` 使用规范 canonicalizer；
- digest 只由一个共享函数计算。

退出条件：value tests 和 schema fixture tests 通过；构造后外部 mutation 不改变 snapshot/digest。

### F2：实现 NodeCatalog assembler

组装顺序：

1. 从 compiled application 解析 locale/presentation；
2. 按 CatalogView 建立有效 `Disclosure`/selected graph；
3. 从有效 view 按 `Index.walk()` 顺序选择节点；
4. 为 root 和每个 parent 建 ordinal；
5. 从 Role 的明确成员字段派生 semantic slot；
6. 从 Index 获取 parent、uses、dependents；
7. 从 node 获取 authored facts；
8. 从 Disclosure active compile 获取 effective instructions；
9. 从 binding 获取 runtime Tool schema；
10. 执行 contributor，并在完整成功后构造 snapshot；
11. 计算 counts、roots、digest。

禁止通过调用业务 Tool 获得任何字段。禁止从 `inspect.getsource()` 猜 source path。

退出条件：Catalog 与 Index/Disclosure 对照测试通过，构建过程没有 Channels open、Tool invocation 和
Telemetry 变化。

### F3：接入 compiled application

为两种 compiled application 增加 `.catalog()`，但避免 server/application 与 introspection 的 import cycle。
可选实现：在方法体内局部 import；更优方案是定义最小 `CompiledCatalogSource` Protocol，让
`NodeCatalog.of` 接受结构兼容对象。

退出条件：Runtime 与 disclosure-only 使用同一调用方式；错误类型和文案稳定；公共 typing test 通过。

### F4：增加 CLI

在现有 `contexture` CLI 增加 `catalog`，复用 `_compiled()`，不另写第二套项目加载逻辑。

参数：

```text
--target
--view application|model|surface
--detail summary|definition
--locale
--select (view=surface 时可重复)
--json
refs... (可选过滤)
```

JSON 模式 stdout 只能是 JSON，说明和 fallback 提示写 stderr。未知 ref 返回非零。Catalog 命令不提供
`--read`、`--allow-write` 或任何 invoke 参数。

退出条件：demo、普通 project、localized project、invalid ref、surface selection CLI tests 全部通过。

### F5：规范与跨语言合同

更新：

- `spec/README.md` / `spec/README.zh-CN.md`；
- `spec/model.md`；
- conformance schema 和 manifest inventory；
- product/incremental manifest；
- Python public API/typing tests；
- TypeScript/Go release-binding fixture inventory（若绑定源码不在本 checkout，记录外部 root 要求，不能伪造已完成）。

退出条件：Python 完整 gate 通过；release binding gate 在已配置 binding roots 上通过；未配置时不得声明三语言
product parity。

### F6：开发者 debug service

Read contract 稳定后再实现，不能反过来由 UI shape 决定 schema。

首版可以使用 Python 标准库 HTTP server 或项目现有轻依赖；不得为一个只读 inspector 强制所有 Contexture
用户安装大型 Web framework。若需要静态 UI 依赖，放在可选 extra。

必需行为：

- 默认 `127.0.0.1`；
- 非 loopback 没有 auth adapter 时拒绝启动；
- read-only GET；
- ETag / If-None-Match；
- app/model/surface view 明确切换；
- tree、dependency、detail、schema、disclosure trace；
- 不挂入 MCP server；
- 不打开 Channels；
- graceful shutdown；
- port collision 给出可执行错误。

退出条件：HTTP contract tests、安全默认测试、浏览器 smoke test 通过。

## 5. OC 实施工作流

### O0：建立 Catalog contributor

新增建议位置：

```text
oc_app/architecture/introspection.py
```

实现 `ArchitectureSourceContributor`，只把现有 `BY_KEY` / `NODE_SOURCE_KEYS` 投影为
`one-creator/source` extension。未知 source key 按现有 architecture validation 失败，不静默忽略。

退出条件：当前 Architecture Role/Skill/Tool 的 source cards 与旧 generator 逐 ref 等价。

### O1：重写 generator 的通用部分

`generate_mcp_role_map.py` 保留：

- 两个 Application 的编译；
- endpoint/server ref/label；
- gateway tools/prompts 的 Host surface 事实；
- Architecture contributor；
- OC envelope digest；
- Markdown 生成。

删除：

- `_member()`；
- `_role()`；
- 手工 `Index.walk()` count；
- 手工 Tool schema 获取；
- 手工 model visibility；
- Contexture `Role` 内部类型导入；
- 与框架重复的 catalog canonicalizer。

允许保留 OC envelope canonicalizer，但应复用 Contexture 公开 canonical JSON helper 或明确只对外层做同合同
canonicalization，不能复制第二份不同算法。

退出条件：generator 中不存在通过具体 Node 类型拼标准 meta 的逻辑。

### O2：生成 v2 artifact

新增：

```text
cockpit/panel/resources/role-map/current.v2.json
```

实施中先保留旧 artifact 做一次性共同语义对照；在最新 `master` 上确认 540 个节点零差异且所有 consumer 已切换后，在同一
迁移窗口删除 `current.v1.json`。`--check` 现在验证唯一的 v2 JSON 和 Markdown，输出包含两个 inner
catalog digest 和一个 outer digest。

需要一个差异验证器把 v1 与 v2 投影到共同语义后比较：

- surface metadata；
- roots 和 Role containment；
- node counts；
- name/description；
- Role/Skill instructions；
- Tool read_only/input_schema；
- uses；
- Architecture sources。

退出条件：共同语义零差异；只有 shape/schema/digest 发生变化。

### O3：TypeScript contract 升级

新增或生成：

```text
ContextureNodeCatalogV1
ContextureNodeDescriptorV1
ContextureMemberDescriptorV1
ContextureRoleDefinitionV1
ContextureSkillDefinitionV1
ContextureToolDefinitionV1
McpRoleMapV2
```

禁止把扁平 catalog 再立即转换成一套长期存在的 OC Node DTO。提供短小 accessor：

```text
catalogByRef(catalog)
catalogRoots(catalog)
catalogChildren(catalog, ref, slot?)
catalogSearchText(node)
catalogTreeRows(catalog)
```

这些 accessor 是 view helper，不是第二个 authority schema。

退出条件：Panel 和 web-next 不再依赖 `RoleMapRole.roles` 递归合同。

### O4：Panel loader 与 API

`loadRoleMap()` 演进为严格 v2 loader：

1. `OC_ROLE_MAP_PATH` 显式路径优先；
2. 默认只查找 `current.v2.json`；
3. 显式路径缺失不回退 bundled artifact；
4. 分别验证 outer/inner digest；
5. 缓存记录文件路径、stamp、digest，测试可清 cache；
6. 失败信息指出 schema、outer digest 或具体 surface inner digest。

保留 `/api/system/role-map` 路径以减少无意义路由迁移，响应 schema 升级为 v2。ETag 继续使用 outer digest。

若生产 deployment 存在旧 Panel binary 与新 artifact 交叉窗口，release bundle 必须同时带 v1/v2，直到切换
完成。

退出条件：304、cache header、missing explicit file、bad outer digest、bad inner digest tests 通过。

### O5：Architecture Surface 适配

替换当前递归 `flatten()`：

- tree 由 roots、parent_ref、members(slot=child/pre/post) 构建；
- 默认 tree 是否显示 process Role 必须明确。建议显示并标注 process slot，不再由旧递归实现偶然决定；
- Skill/Tool detail 直接从 descriptor union 获取；
- Role 显示 authored 与 effective instruction 的标签，默认主视图显示 effective，开发详情可展开 authored；
- presentation title 用于人类标签，machine name/ref 保持可见；
- search 覆盖 ref、name、description、presentation、instructions、uses 和 extension source；
- Runtime Tool schema 仅在 `execution_available=true` 时渲染；
- disclosure-only Tool 明确显示“结构披露，无执行合同”。

退出条件：现有深链 `role_ref` 可恢复；Role/Skill/Tool 三种详情、搜索、展开、双 surface 切换 E2E 通过。

### O6：Team tree 适配

`buildTeamTreeSnapshot()` 继续连接 Catalog 与 Team roster，但不复制整个双 surface：若客户端只需要 Runtime
Team 子树，可在响应中明确引用 `role_map_digest` 并投影所需节点，减少重复 payload；是否本轮收缩由性能
测量决定，不能在无证据时改变 API。

业务 join 规则保持：

- Contexture `team/<profile>` 是 capability structure；
- Team roster 提供 division/Hand/project/assignable；
- roster 缺失时结构节点仍可见，但业务字段为 unavailable，不伪造；
- roster 多出没有 Contexture Role 的 Profile 时 fail/diagnostic 行为保持现有约束。

退出条件：Team Role 目录、capability member、Tool contract、roster metadata 和 unavailable path 测试通过。

### O7：Markdown 与文档生成

`mcp-role-map.md` 继续由同一个 v2 artifact 生成，不能直接重新遍历 compiled objects。

更新文档说明：

- Node 标准字段来自 `contexture.node-catalog/v1`；
- OC envelope 只聚合两套 Application 和业务 extension；
- Architecture source 属于 `one-creator/source`；
- Cockpit 和静态 Markdown 消费同一 artifact；
- Developer debug inspector 与 Architecture MCP 不是同一概念。

退出条件：`--check` 能发现 JSON 或 Markdown 任一 stale；设计文档 node counts 与 catalog counts 一致。

### O8：移除旧路径

在所有 consumer、deployment 和 rollback window 验证完成后：

- 删除 v1 artifact 生成；
- 删除递归 `RoleMapRole` contract；
- 删除 v1 loader fallback；
- 删除 generator 的旧 helper；
- 清理只为 v1 shape 存在的 fixtures；
- 更新 agent interface gate 和 release manifest；
- 搜索仓库确保 `oc.mcp-role-map/1` 只存在于明确的历史文档/迁移测试。

退出条件：fresh clone/build 不产生或读取 v1；无运行代码引用旧 schema。

## 6. 文件级预期改动

### 6.1 Contexture

新增或修改：

```text
vendor/contexture/contexture/introspection.py
vendor/contexture/contexture/server/application.py
vendor/contexture/contexture/cli/main.py
vendor/contexture/contexture/cli/usage.py
vendor/contexture/contexture/__init__.pyi          # 若 convenience API 需要
vendor/contexture/spec/node-catalog.schema.json
vendor/contexture/spec/fixtures/*node-catalog*
vendor/contexture/spec/golden/*node-catalog*
vendor/contexture/spec/model.md
vendor/contexture/spec/conformance.md
vendor/contexture/tests/test_introspection.py
vendor/contexture/tests/test_catalog_cli.py
vendor/contexture/tests/test_public_api.py
vendor/contexture/tests/test_layering.py
vendor/contexture/tests/typing/*
vendor/contexture/scripts/product_manifest.py
vendor/contexture/scripts/incremental_manifest.py
```

Debug slice 另增：

```text
vendor/contexture/contexture/debug.py
vendor/contexture/tests/test_debug.py
```

具体路径以现有目录规则和 layering test 为准；不得为了迁就本计划而削弱现有测试。

### 6.2 One Creator

新增或修改：

```text
oc_app/architecture/introspection.py
tools/architecture/generate_mcp_role_map.py
cockpit/contract/role-map.ts
cockpit/contract/team-tree.ts
cockpit/panel/src/role-map.ts
cockpit/panel/src/team-tree.ts
cockpit/panel/src/server.ts
cockpit/panel/tests/role-map.test.mjs
cockpit/panel/tests/team-tree.test.mjs
cockpit/web-next/src/surfaces/operations/architecture-surface.tsx
cockpit/web-next/src/surfaces/operations/team-graph.tsx
cockpit/web-next/src/query/operations.api.ts
cockpit/web-next/ui-contract/fixtures.ts
cockpit/web-next/e2e-system/journeys/system/health-and-architecture.spec.ts
cockpit/web-next/e2e-system/journeys/team/draft-governance.spec.ts
cockpit/panel/resources/role-map/current.v2.json
docs/design/30-interfaces/mcp-role-map.md
tools/verification/agent_interface_gate.py
```

实施前逐文件确认当前名字和职责，避免因计划路径过时创建第二套文件。

## 7. 测试矩阵

### 7.1 Framework unit

| Case | 必须证明 |
| --- | --- |
| runtime definition catalog | Role/Skill text、Tool schema/read-only 正确 |
| disclosure-only catalog | Tool 无伪造 schema/read-only |
| application view | Prompt roots 和全部节点出现一次 |
| model view | Prompt roots/不可见节点不出现 |
| surface view | selection 单调收窄，不能恢复排除分支 |
| process Role | slot、authored/effective instruction 正确 |
| uses/dependents | 双向关系来自 Index，顺序稳定 |
| presentation | title/localized description 与 locale resolver 一致 |
| contributor | namespace、JSON validation、atomic failure |
| determinism | 重复 build byte-identical，Python/Node digest 一致 |
| lifecycle | 0 Channels open、0 Tool call、0 telemetry mutation |
| existing gateway | golden byte-for-byte 不变 |

### 7.2 Framework CLI/HTTP

| Case | 必须证明 |
| --- | --- |
| `catalog --json` | stdout 为纯 JSON |
| unknown ref | 非零退出，错误可执行 |
| surface without select | 构造期拒绝 |
| non-loopback debug | 无 auth 时拒绝 |
| ETag | matching request 返回 304 |
| endpoint detail | summary/definition 不混淆 |
| shutdown | 无残留线程/port |

### 7.3 OC generation

| Case | 必须证明 |
| --- | --- |
| v1/v2 one-time semantic parity | 迁移时 540 个节点公共事实零差异；v1 不留作运行输入 |
| two surfaces | Runtime/Architecture 独立 digest 与 mode |
| Architecture source | 每个旧 source card 在 extension 中等价 |
| stale artifact | JSON/Markdown 任一变化使 `--check` 失败 |
| portable digest | Python 生成、Node 验证一致 |
| no custom traversal | generator 不访问 concrete node internals |

### 7.4 Cockpit unit/component/E2E

| Case | 必须证明 |
| --- | --- |
| flat tree projection | parent/member order 和展开正确 |
| deep link | Role/Skill/Tool ref 可恢复 |
| search | text/schema/source 命中并保留 ancestor |
| Runtime Tool | schema 和 read/write 标识正确 |
| Architecture Tool | 明确不可执行 |
| Role instruction | effective/authored 不混淆 |
| dual surface | tab 切换保留正确 selection |
| Team join | Profile business meta 与 capability tree 正确连接 |
| unavailable | 不用假数据降级 |
| caching | digest ETag/304 正确 |

## 8. 完整验证门禁

### 8.1 Contexture focused

```bash
cd vendor/contexture
uv run --extra dev pytest -q tests/test_introspection.py tests/test_catalog_cli.py
uv run --extra dev pyright
uv run --extra dev ruff check contexture tests scripts
```

### 8.2 Contexture full

```bash
cd vendor/contexture
uv run --extra dev pytest -q
uv run --extra dev pyright
uv run --extra dev ruff check contexture tests scripts
uv run --extra dev validate-pyproject pyproject.toml
uv run python scripts/verify_porting_contract.py
uv run python scripts/product_manifest.py --check
uv run python scripts/incremental_manifest.py
uv run python scripts/verify_porting_contract.py --release-bindings
```

### 8.3 OC focused

以仓库实际 package script 为准，至少执行：

```bash
uv run python tools/architecture/generate_mcp_role_map.py --check
uv run python -m oc_app.tests.check_node_catalog_introspection
node --test cockpit/panel/tests/role-map.test.mjs
node --test cockpit/panel/tests/team-tree.test.mjs
```

以及 web-next 的 typecheck、unit/component、UI contract 和两条相关 system journey。

### 8.4 OC aggregate

```bash
uv run python tools/verification/agent_interface_gate.py offline
```

再运行 repository 对 contexture、Panel、Cockpit build 和 docs freshness 已声明的聚合 gate。不得用更新 golden
掩盖协议差异；任何 golden 变化需先审查生产者语义和 byte diff。

## 9. 迁移与提交顺序

建议保持以下可独立审查的提交：

1. `contexture: specify node catalog contract`；
2. `contexture: implement immutable node introspection`；
3. `contexture: add catalog CLI and conformance`；
4. `contexture: add developer inspector`；
5. `oc: generate role map v2 from node catalogs`；
6. `cockpit: consume flat contexture node catalogs`；
7. `oc: retire custom role traversal and role-map v1`；
8. `docs: reconcile role map and developer workflow`。

若工作区要求一个最终提交，也应按以上顺序在 diff 中分 slice 完成和验证，避免把框架协议、OC 迁移、UI
改造和生成物同时调试。

## 10. 回滚策略

### 10.1 Framework

Node Catalog 是新增只读 API，不改变 MCP wire。回滚可删除 catalog/debug 入口而不迁移业务数据。

### 10.2 OC 双生成期

Panel 可切回 v1 artifact；generator 继续生成 v1；Runtime/Architecture MCP 不受影响。

### 10.3 v1 删除后

保留最后一个同时携带 v1/v2 artifact 的发布包。若新 Panel 出现问题，回滚整个 Panel release，而不是让新
contract 与旧 binary 任意交叉。

### 10.4 禁止的回滚方式

- 不回滚 Contexture Runtime graph 声明来修 UI；
- 不在 Panel 手工拼临时 Node 字段；
- 不让 debug service 直接读取 Python object 绕开 Catalog；
- 不恢复两套 digest 算法；
- 不把旧递归 schema 重新命名为 v2。

## 11. 风险与缓解

| 风险 | 缓解 |
| --- | --- |
| Catalog 无意改变 agent payload | golden byte identity；Catalog 不进入 gateway |
| authored/effective instructions 混淆 | 独立字段和 UI 标签 |
| disclosure-only Tool 被显示为可执行 | schema 条件约束和 fixture |
| process Role 在新 flat tree 中丢失 | member slot 是标准字段 |
| source metadata 进入框架词汇 | namespaced contributor，由 OC 拥有 |
| 完整 instructions 远程泄漏 | loopback 默认、独立鉴权、detail/view 明确 |
| digest 在 Python/Node 不一致 | 规范 canonical vectors + portable tests |
| generated artifact 与运行版本不一致 | digest、freshness gate、release bundle pinning |
| UI 为方便再造 DTO | 直接引用 Catalog contract，只允许 view accessor |
| 其他 Module 把 Catalog 当业务 authority | 文档明确它是 read model，不用于授权/执行决策 |
| 大图 payload 性能 | summary/definition 分层、flat lookup、ETag，测量后再分页 |
| 跨语言 binding 未同步 | conformance ledger，不提前声称 parity |

## 12. 对 OC Module 的使用约束

Node Catalog 可用于：

- Cockpit 展示和搜索；
- 架构审查和 impact analysis；
- CI diff、文档和 drift detection；
- Team 能力目录与业务 roster 的只读连接；
- developer debug 和支持诊断。

Node Catalog 不可用于：

- 判断 principal 是否被授权调用 Tool；
- 代替 owner Module API；
- 从 `read_only` 推导业务数据访问权限；
- 自动修改 Role/Skill/Tool；
- 把不存在的业务实体从节点结构“补出来”；
- 作为 Task assignment 的唯一实时 authority；
- 绕过 MCP/HTTP 的执行入口直接调用 handler。

内部 Module 需要业务事实时继续依赖 typed application projection，例如 Team ProfileDescriptor，而不是依赖
Contexture Node object 或 generic extension map。

## 13. 完成定义

对本次变更范围，只有同时满足以下条件才算完整落地：

1. `contexture.node-catalog/v1` 有中立 schema、fixture、golden 和 digest contract；
2. Runtime/disclosure-only 两类 Application 都有公共 Catalog API；
3. Catalog 不打开 Channels、不调用 Tool、不改变 Telemetry；
4. CLI 能查询、导出并稳定 diff；
5. Developer debug service 使用 Catalog，而不是另写遍历；
6. OC generator 不再拼 Role/Skill/Tool 标准字段；
7. Architecture source 通过 namespaced contributor 进入；
8. Panel 验证 outer/inner digest，并从 v2 提供 API；
9. Cockpit Architecture 和 Team 页面消费新合同；
10. v1 运行路径和自定义 traversal 被删除；
11. 静态 JSON、设计文档、UI fixture 和 release artifact 全部重建；
12. Contexture focused/full gates 通过；
13. OC focused/typecheck/UI/E2E 以及 aggregate 中所有受本次变更影响的阶段通过；
14. 旧 MCP golden byte-for-byte 不变；
15. 文档明确 Catalog 是 read model，Architecture MCP 是独立业务 Application，debug service 是开发工具；
16. 没有未说明的 skipped test、手工 artifact 修改或 parity 声明缺口。

任何一项未满足，状态只能是 partial，不能称为“Node Catalog 与 OC 适配完成”。若整仓 aggregate 因任务
开始前已存在、又不能在未获授权时覆盖的用户生成物而不能产生全绿 receipt，必须逐项列出阻塞、证明它与
本次变更边界无关，并保持原文件不动；不得把这种环境边界伪装成 pass，也不得为追求绿灯破坏用户工作。

## 14. 当前工作区实施台账

### 14.1 Framework 已落地切片

| 能力 | 实现锚点 | 强制证据 |
| --- | --- | --- |
| immutable Catalog/value model | `vendor/contexture/contexture/introspection.py` | frozen descriptors；构造期 JSON freeze；跨节点 graph invariant 校验 |
| Runtime/unbound 编译接入 | `vendor/contexture/contexture/server/application.py` | 两类 compiled Application 共用 `NodeCatalog.of` |
| 明确 schema 的生成式 proxy Tool | `vendor/contexture/contexture/core/model/tool.py`、`server/binding.py` | 同一 Draft 2020-12 schema 用于 disclosure 与调用前 validation |
| 语言中立合同 | `vendor/contexture/spec/node-catalog.schema.json`、`spec/node-catalog/`、`spec/golden/node-catalog.json` | producer 生成 golden；不混入不可变 0.16 MCP asset inventory |
| CLI | `contexture catalog` | snapshot/query、三 view、两 detail、locale、surface selection |
| Debug adapter | `contexture debug`、`contexture/debug.py` | 默认完整 application forest；loopback-only；Host/Origin/CSP；ETag/304；无写入/调用路由 |
| 规范与中英文文档 | `spec/model.md`、`spec/conformance.md`、`docs/10-*`、handbook | 明确 read model、binding 边界、跨语言 claim 边界 |

完整 descriptor 不放在 `ContextNode`/`Role` 上。Node class 仍只拥有 intrinsic declaration facts；ref、parent、
selection、locale、effective text 与 Tool binding schema 必须到 compiled graph 才成立，所以权威 assembler 位于
`NodeCatalog`。这是本次对“它是否应该下沉到 Role 继承的 Node 类”的最终回答。

OC 原有 external MCP proxy 依赖一个未由 Contexture 正式提供的显式 schema seam。迁移时将它收敛为公共
`ExplicitSchemaTool`/`ExplicitSchemaBinding`：声明 schema 先通过 Draft 2020-12 meta-schema 校验，再由同一个
validator 拒绝非法调用，避免“Catalog 展示一份 schema、运行时按 Python `**kwargs` 接受另一份合同”。

### 14.2 One Creator 已落地切片

| 能力 | 实现锚点 | 当前结果 |
| --- | --- | --- |
| source contributor | `oc_app/architecture/introspection.py` | `one-creator/source` 精确覆盖每个 Architecture ref |
| generator | `tools/architecture/generate_mcp_role_map.py` | 不再导入 concrete `Role`、手工 walk/count/schema/visibility |
| artifact | `cockpit/panel/resources/role-map/current.v2.json` | 两个 inner catalog digest + outer digest；v1 已退出运行路径 |
| OC fail-closed gate | `oc_app/tests/check_node_catalog_introspection.py` | schema、digest、counts、execution boundary、source、实时编译/生成物一致性 |
| Panel contract/loader | `cockpit/contract/role-map.ts`、`cockpit/panel/src/role-map.ts` | flat accessors；outer/inner digest；显式路径不回退；缓存/ETag 保留 |
| Cockpit consumers | `architecture-surface.tsx`、`team-graph.tsx`、`team-object.tsx` | Role/Skill/Tool、process slot、authored/effective、schema/unbound、sources、search/deep link |
| aggregate gate | `tools/verification/agent_interface_gate.py` | generator freshness 后立即执行 Node Catalog 专用门禁 |

一次性 v1/v2 对照把两种 shape 投影到同一语义后比较了 540 个节点，差异为 0；随后才删除 v1 artifact、
递归 contract 和 loader fallback。历史 brief/research 中出现 `current.v1.json` 仅是历史记录，不是运行引用。

### 14.3 验证记录

下表记录最终实施验证；不能用“局部测试通过”替代未执行项。

| Gate | 当前状态 |
| --- | --- |
| Contexture full pytest | pass，547 tests / 567 subtests |
| Contexture pyright + ruff + package metadata | pass，pyright 0 errors；ruff/validate-pyproject 通过 |
| Contexture porting/product/incremental/release bindings | pass（Node Catalog 明确为 post-0.16 extension） |
| Contexture wheel/sdist | pass，`uv build`、`twine check --strict`、隔离安装导入与 consumer pyright/执行均通过 |
| OC generator + Node Catalog fail-closed gate | pass，Runtime 82 Role / 63 Skill / 365 Tool；Architecture 23 Role / 1 Skill / 6 Tool |
| v1/v2 迁移语义对照 | pass，540 个节点逐节点投影差异为 0 |
| Panel build/unit | pass，最新 `master` 80 tests |
| Cockpit lint + production build | pass |
| Cockpit real-browser UI contract + a11y | pass，最新 `master` 为 98/98 UI contract、62/62 axe audit（含 500/1100 Role 压力场景） |
| Contexture Debug UI real-browser smoke | pass；完整 metadata 搜索与 Tool schema detail，无 console error |
| OC system E2E | pass，13/13；完整套件连续运行两次均通过 |
| Runtime/Architecture Hand release freshness | pass，3 个 provider target 各自重建并校验 |
| Contexture source lock/materialization | pass；框架已推送 upstream `master`，OC 直接固定 commit `27f20868fe74ed4ebe7807c2f5f65572301c8745`，不再维护重复 patch |
| OC unified offline aggregate | pass，72/72 steps；contracts、catalog、routing、runtime、source locks、releases、deployment、E2E、hygiene 全部通过 |
| repository diff/schema/generated-artifact final audit | pass；见 14.4 的 clean integration 与原工作区保护说明 |

### 14.4 整仓 receipt 与受保护工作区的收口

最初实施发生在带有用户既有修改的工作区。为避免覆盖 `distribution/.gen/releases/`、`ops/compose/stack.yml`
和 `.gen/ops/core/` 中不属于本任务的内容，集成阶段改在从最新远端 `master` 创建的独立 clean worktree 中完成；
原工作区及其未提交内容始终保持不动。

clean worktree 中先把 Contexture 上游提交固定到
`27f20868fe74ed4ebe7807c2f5f65572301c8745`，再用官方生成器同步 source lock、release 与 runtime artifact，最终执行：

```text
uv run python tools/verification/agent_interface_gate.py offline \
  --report-dir .oc/verification/20261105-node-catalog-final-offline
```

最终 receipt 为 `pass`：72/72 steps，累计 1320.0 秒；完整 system E2E 为 13/13、16.5 分钟，结束后
`resources: 0`。此前在同一集成序列上的另一轮完整 system E2E 也为 13/13，因此 J04 的布局修复与 J07 的
后台刷新竞争修复都获得了重复的真实浏览器证据。receipt 还覆盖 34/34 owner-module contracts、Node Catalog
实时编译/生成物一致性、三类 release freshness、5 个 source locks、deployment plan、6 个 generated runtime
artifacts、final architecture 与 repository hygiene；没有 skipped step，也没有用手工修改 artifact 代替生成器。

### 14.5 最终架构裁决

节点 meta 是底层且通用的能力，但它不应等同于把完整 descriptor 塞进 `Role` 基类。最终分层为：

1. `ContextNode`/`Role`/`Skill`/`Tool` 保有自身声明事实；
2. `CompiledApplication` 在 graph、selection、locale、binding 都确定后提供权威 `NodeCatalog`；
3. `NodeMetadataContributor` 只承载命名空间化的业务扩展，不污染框架核心词汇；
4. CLI、debug service、OC generator、Panel 和 Cockpit 都消费同一份 Catalog contract；
5. execution、authorization 与业务 authority 永远不从只读 Catalog 反推。

因此，这项能力确实被下沉到了框架的最低合理层级，但权威组装点是 compiled graph，而不是单个 Node。这样既让
所有上游系统稳定获取 meta，也避免声明对象承担只有编译后才成立的 parent/ref/visibility/schema 事实。
