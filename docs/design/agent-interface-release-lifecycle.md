---
doc: design
title: "Agent 接口终态关系与 Release 生命周期"
status: current
summary: "Domain 持业务语义，Brain MCP 与 Agent Profile 从同一 DomainSurface 平级编译机器面和身份面，Distribution 以同源摘要 join 后适配各 Hand；本文固定从事实变化到用户端收敛的生成、触发和原子发布边界。"
canon_ref: agent-interface-compilation
adrs: ["0117", "0115", "0113", "0112", "0110", "0103", "0101", "0099", "0055", "0045", "0046", "0036", "0034"]
last_reconciled: "2026-08-16"
---

# Agent 接口终态关系与 Release 生命周期

## 0. 本文拥有的决策

[`agent-interface-compilation.md`](agent-interface-compilation.md) 拥有四个模块的协议、字段和内部实现；
本文只拥有一个正交视角：**一项事实改变以后，谁重新编译什么、在哪里合流、什么时候发布、什么时候真正
改变用户端。**

终态只有一条主链、两个平级分支和一个安装适配层：

```text
                         business source truth
                                  │
                                  ▼
                 Domain compile → DomainSurface(D)
                                  │
                    ┌─────────────┴─────────────┐
                    │                           │
                    ▼                           ▼
              Brain MCP compile          Agent Profile compile
            McpClientManifest(D)         AgentProfileRelease(D)
                    │                           │
                    └─────────────┬─────────────┘
                                  ▼
                    Distribution resolve / join
                                  │
                   plan → render → package → publish
                                  │
          ┌───────────────┬───────┴───────┬───────────────┐
          ▼               ▼               ▼               ▼
     Claude Code        Codex           Hermes       future Hand
          └───────────────┴───────┬───────┴───────────────┘
                                  ▼
                         oc join / oc sync
```

这里的 `D` 是同一份 `DomainSurfaceCatalog` 的内容摘要。Brain MCP 和 Agent Profile **不生成彼此，也不以
彼此为真相源**；Distribution 只有在两份输入都声明源自同一个 `D` 时才允许 join。

## 1. “一项事实一个 owner”不是“所有事实都在 Domain”

终态原则是：**每种事实恰好有一个 owner**，不是把所有事实塞进 `domain/`。

| 事实种类 | 权威 owner | 下游只允许做什么 |
|---|---|---|
| 业务对象、字段、不变量、操作与资源语义、OperatorSpec | 具体 Domain | 反射、引用、校验，不重新定义 |
| Business Role、Business Skill、Resource、selector、binding、Hand 适用范围 | Team Domain | 投影为 Business Profile，不把 Team 变成第二套 MCP 注册表 |
| System Profile policy、system skill 与 Agent 身份内容 | Agent Profile | 与 Domain OperatorSpec 合成可分发 Profile |
| MCP tool/resource 的真实 wire binding、最终 schema、endpoint | Brain MCP | 从真实注册面导出 Client Manifest |
| 认证、scope、approval、audit 与请求期授权 | Brain MCP runtime | 每次请求判定，不烘焙进 Profile 或安装包 |
| target 特性矩阵、原生路径、降级规则、安装事务与 lifecycle | Distribution | 把上游 release 适配成各 Hand 的原生形态 |

因此 Domain 锁死的是**业务语义根**。Agent 怎么理解身份、MCP 怎样在线上暴露、不同 Hand 把文件放哪里，
仍分别由 Agent Profile、Brain MCP 和 Distribution 拥有。把这些也移入 Domain 会让 Domain 再次吸收运行时与
平台知识，破坏上次分层迁移的目的。

## 2. 四个模块的终态关系

### 2.1 Domain：语义编译根

Domain 编译器从各一级公民的 typed model、Manager、DomainDefinition、OperationSpec 与
ContextProtocol 生成 `domain/.gen/domain-surfaces.v2.json`。它回答：

- 系统中有哪些稳定的 `OperationRef` / `ResourceRef`；
- 每个操作的输入输出、风险与语义是什么；
- 哪些 Operator 代表 System Profile 的业务职责；
- 哪些内容可以被两个下游分支可靠引用。

DomainSurface 是可重建的机器合同，不是另一份人工 authority。普通实例 CRUD 只改变运行数据，不会自动重打
Agent 接口；只有闭集、schema、操作或披露合同改变，才进入 release 图。

### 2.2 Brain MCP：机器可调用面的编译分支

Brain 从 Domain/Application/Connector source 建立唯一 `SurfaceRegistry`。真实 `server.py` 注册和
`McpClientManifest` 都从这个 registry 派生，因此 manifest 描述的是 FastMCP decorator、参数注入和最终
schema 处理后的**真实 wire 面**，不是对 Domain 的第二次猜测。

这条分支必须在 Brain 的构建/运行环境中完成。它拥有“逻辑操作怎样成为 tool/resource”以及 endpoint，
但无权决定哪个 Agent 身份应该学习或使用该操作。

### 2.3 Agent Profile：Agent 身份面的编译分支

Agent Profile 同时消费两类上游：

- `DomainSurface.operator` + `agent-profile/system` policy/skill，生成 System Profile；
- Team Domain 的公开 Role/Skill/Resource/Hand view，生成 Business Profile。

产物是内容寻址的 `AgentProfileRelease`。它告诉 Agent “你是谁、何时做、怎么做、需要哪些逻辑能力”，但
不持 MCP endpoint、目标机路径或请求期权限。

### 2.4 Distribution：唯一 join 与 Hand 适配层

Distribution 只消费公开制品：`AgentProfileRelease`、`McpClientManifest`，再叠加自己拥有的
EntrypointSpec 与 TargetDescriptor。它依次执行：

```text
resolve/join → validate → plan → render → package → publish → apply/reconcile
```

`plan` 只决定逻辑安装内容，不产生目标字节；`render` 才生成 Claude Code、Codex、Hermes 或未来 Hand 的
原生路径和格式。Distribution 不回读 Domain、Team、Brain 源码补事实，也不把已解析结果写回上游。

## 3. 三端与未来端怎样保持一致

各 Hand 的**业务语义与逻辑能力集合保持一致**，原生暴露形态不要求逐字节相同：

| 必须一致 | 允许由 Distribution 适配 |
|---|---|
| Profile stable ref 与版本 | agent / skill / command 的目标原生文件格式 |
| 所需 OperationRef / ResourceRef | MCP 配置位置和启动方式 |
| MCP 逻辑 binding 与 endpoint 语义 | target 原生入口、hook 与 lifecycle |
| 安全边界与不可静默扩权规则 | 明示的 feature downgrade 或 unsupported fail |
| release provenance 与 source digest | 安装目录、缓存目录与原生校验器 |

所以不同端的“可见文件数量”或原生入口数量可以不同，但这种差异只能来自 Distribution 中显式、可测试的
TargetDescriptor/feature matrix。不能因为某端历史上容易塞文件，就让它获得额外业务能力；也不能用安装适配
掩盖语义缺失。未来新 Hand 只新增 adapter 和目标契约，不增加新的业务编译层。

## 4. 生成的动态过程

### 4.1 当前已实现的显式链

当前生成是显式 build，不是常驻 watcher，也不是 `oc sync` 时在用户机临时编译：

```text
1. python3 domain/compiler/build_surfaces.py

2a. python3 brain-mcp/ops/compile-client-manifest.py   ┐
2b. python3 agent-profile/ops/compile.py               ┴ 可并行

3. python3 distribution/package/build_release.py

4. publish / serve

5. 用户端 oc join 或 oc sync，事务性 apply/reconcile
```

CI 的 `--check` 是 fail-closed 漂移门，只验证仓内制品是否与源码一致；它不替开发者改写并提交生成物。
`oc sync` 也不触发服务端编译，只拉取已经发布的 bundle。活跃会话不热替换 Agent 接口；同步后的新会话使用
新 release。

### 4.2 终态增量触发矩阵

触发以**制品摘要和依赖图**为准，路径匹配只负责决定先检查谁，不能作为正确性依据。

| 变化源 | DomainSurface | Brain Manifest | Profile Release | Distribution |
|---|:---:|:---:|:---:|:---:|
| Domain model / Manager / Definition / closed set | 重编 | 重编 | 重编 | 重编 |
| Team Role / Skill / Resource / Hand | 通常不变 | connector/wire 变化时 | 重编 | 重编 |
| Agent Profile system policy / skill / profile content | 不变 | 不变 | 重编 | 重编 |
| Brain tool/resource/binding/endpoint | 不变 | 重编 | 不变 | 重编 |
| Distribution target/entrypoint/render/install policy | 不变 | 不变 | 不变 | 重编 |
| 普通业务实例 CRUD | 不变 | 不变 | 不变 | 不变 |
| auth/token/scope/approval policy 或状态 | 不变 | 通常运行期生效 | 不变 | 不变 |

“通常不变”的例外必须显式：如果运行数据实际参与 Profile/Resource 的封闭枚举、适用范围或 schema，它已经不再
是普通 CRUD，而是 release source，应提升为声明并进入上表。

## 5. 一致性、原子性与失败语义

一次 release 必须满足以下不变量：

1. `AgentProfileRelease.catalog.inputs.domain_surface == McpClientManifest.source_revision == D`；
2. 所有 Profile requirement 都能通过 stable ref 在 Brain Manifest 中 join，或命中明确的 optional policy；
3. 所有目标包来自同一次已验证的输入集合，不能混用新 Profile 与旧 Brain Manifest；
4. 构建先进入 staging，全部 target gate 通过后才原子发布；任何一步失败都保留上一版可用 release；
5. apply 只修改该 bundle 的 owned files，失败可回滚，相同 digest 必须 no-op；
6. install healthy 需要目标原生 validator 与 MCP initialize/必要探针通过，不以“文件已复制”冒充完成。

这使 release 形成单向状态机：

```text
source-valid → compiled → cross-compatible → packaged
             → published → installed → healthy
```

任何阶段的成功都不能跳过后一阶段的证据。

## 6. 触发机制的终态方向：单一 release orchestrator

长期应有一个仓库级 `oc-release` 入口负责执行依赖图、并行化两个编译分支、同源校验、全目标构建、验证和
原子发布。它是**编排器，不是第五个 authority、不是新编译层，也不拥有任何业务字段**。

合理的触发边界是：

- 合并到 release branch 后显式触发，或由维护者显式执行；
- 不在每次文件保存、普通 CRUD、Agent session 启动或 `oc sync` 时隐式重编；
- 发布完成后，各 Hand 由 `oc join/sync` 显式收敛；常驻 Hermes 可由同一发布回执触发受控 reconcile；
- session start 最多提示本地 release 落后，不在活跃 session 中静默更换能力面。

当前**不实施** `oc-release`。一级公民 `materialize/` 退役仍在改变 compile/views/governance/Distribution
的生产者路径；此时建设总编排器会把过渡路径固化成新 API。开放项和重新启动条件记录在
[`docs/TODO.md`](../TODO.md)；只有
[`一级公民目录职责收敛与 materialize 退役实施计划`](../briefs/domain-layout-compile-views-governance-refactor-plan.md)
完成验收后，才重新设计命令名、变更选择算法、发布后端与 CI 触发。

## 7. 代码锚点

- DomainSurface 编译：`domain/compiler/build_surfaces.py`
- Agent Profile 编译：`agent-profile/ops/compile.py`
- Brain Client Manifest 编译：`brain-mcp/ops/compile-client-manifest.py`
- Distribution 同源 join：`distribution/resolve/release_resolver.py`
- Distribution 构建：`distribution/package/build_release.py`
- bundle 只读发布面：`brain-mcp/app/http/bundle_routes.py`
- 当前漂移门：`.github/workflows/domain-validate.yml`、`.github/workflows/team-roster-validate.yml`
- 当前局部发布入口：`tools/release-cockpit.sh`、`team/governance/pipeline/apply/apply.sh`

这些锚点描述当前地面事实；第 6 节的 `oc-release` 是明确延期的优化方向，不得从本文推断它已经存在。
