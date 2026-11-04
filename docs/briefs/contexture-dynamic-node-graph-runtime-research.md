---
doc: research
title: "Contexture 动态 Node Graph、运行时热更新与跨语言扩展机制研究"
status: proposed
owner: agent-interface
summary: "为下一轮架构评审完整记录 Contexture 从静态声明演进为可动态增删改查、版本化激活且 Catalog 与 Runtime 同源的 Node Graph 所涉及的需求、约束、现状差距、开源系统证据、候选方案、推荐假设与验证计划。"
created: "2026-11-05"
last_reconciled: "2026-11-05"
related:
  - contexture-node-catalog-and-oc-adoption-implementation-plan
  - ../../vendor/contexture/docs/10-compiled-node-introspection-design.md
  - ../design/30-interfaces/mcp-role-map.md
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}, "MD013": false} -->

# Contexture 动态 Node Graph、运行时热更新与跨语言扩展机制研究

> **文档定位：供架构评审使用的研究输入，不是最终 ADR，也不授权立即实施。**
> 本文刻意区分“用户已经确认的需求”“从现有代码得到的事实”“外部系统已经证明的模式”与
> “仍需评审和原型验证的推荐假设”。明天的评审可以逐项接受、修改或推翻建议，但不应遗漏本文列出的
> 需求、约束、失败模式和证据。
>
> **研究日期：2026-11-05。** 外部资料只采用项目官方文档、官方规范或官方源码仓库；所有链接集中列在
> 第 18 节，并在正文首次使用处直接引用。

## 0. 执行摘要

这次需求已经超出“让 Catalog 自动刷新”的范围。真正的问题是：**Contexture 在服务启动后，Role、Skill、
Tool 组成的多根 Node Graph 会持续变化；框架必须让定义、可执行运行时和可观察 Catalog 在同一个版本上
一起变化，并对读写、验证、激活、并发、失败和回滚给出跨语言一致的语义。**

研究得到的首要判断是：不应把它实现成 Python 动态创建 class、JavaScript `eval` 或 Go 原生 plugin
组成的“跨语言热编译系统”。这条路线无法给 Python、Go、JavaScript 提供相同的安全性、可卸载性、版本
隔离和失败语义。尤其 Go 官方明确说明原生 plugin 支持平台有限、不能关闭，并且 host 与 plugin 必须用
完全匹配的工具链和依赖构建；这不适合作为框架的通用地基。

更有证据支撑的方向是把系统拆成四层：

```text
Authoring frontends
  Python classes / Go builders / JS objects / JSON / business controllers
                         │ lower
                         ▼
Versioned Graph Definition / IR
  stable node_id + typed Role/Skill/Tool specs + relations + binding descriptors
                         │ validate + compile
                         ▼
Immutable Execution Plan / Runtime Snapshot
  resolved refs + validated dependencies + hydrated bindings + resources
                         │ atomic activation
              ┌──────────┴──────────┐
              ▼                     ▼
       Runtime data plane      Catalog / watch / debug
       pinned to revision      derived from same revision
```

这里的关键不是“数据必须从代码文件里搬出去”，而是**框架必须定义统一的 graph、revision、transaction、
activation 与 introspection 合同**。声明可以继续写在代码里，也可以来自数据库或上层业务；进入动态 host
以后，都要先降低为同一种语言中立的 Graph Definition。现有 Python class 因而保留为优秀的 authoring
frontend 和初始 seed，而不再是运行中唯一、不可变的权威表示。

推荐进一步坚持以下边界：

1. `ContextNode` 只表达单节点的内在定义；CRUD 是 graph aggregate 的事务能力，不应塞进每个 Node 实例。
2. 现有 immutable `CompiledApplication`、`Index` 和 `ApplicationRuntime` 不应被改造成处处可变；在其上新增
   managed runtime/graph host，通过编译新 snapshot 和原子指针切换实现动态性。
3. Node 的稳定 `node_id` 必须与可变的树路径 `ref` 分离；移动、重命名不应改变身份。
4. `NodeCatalog` 是 active runtime snapshot 的派生反射视图，不是第二份真相源，也不是自己热更新的旁路。
5. mutation 先产生 candidate revision，经结构校验、binding 解析、资源预热后再激活；失败时继续服务最后一个
   已知良好的 revision。
6. 一次请求、工具调用或长任务必须绑定一个明确 revision；新请求看到新 revision，旧请求可在有界期限内排空，
   不能在执行中途读到半新半旧的 graph。
7. 动态增加“节点实例/配置”和动态加载“新的可执行实现”是两个问题。V1 优先支持预注册 binding 和远程
   RPC/MCP binding；任意新代码使用新进程/容器部署。Wasm Component Model 可研究为未来可移植 binding，
   但目前不应成为关键路径。
8. Python、Go、JavaScript 的共同标准应落在规范、canonical wire format、错误码、golden corpus 和
   conformance suite，而不是试图共享 native object model。

这套判断与 Node-RED/NiFi 的动态图实例、Kubernetes 的声明与 controller 分离、Envoy xDS/OPA 的版本化
激活、Airflow/Terraform 的代码到中间表示、Airflow/Flink 的运行版本固定、HashiCorp go-plugin 的进程外
扩展机制相互印证。它仍然只是**推荐架构假设**；第 16 节定义了在正式 ADR 前必须完成的原型和否决条件。

## 1. 需求的完整演进与最终表述

### 1.1 最初诉求：透明、标准的 Node 元信息

最初问题是 Contexture 本质上已经是 Agent 的导航器，但用户和上层业务无法通过一个稳定接口看到每个节点的：

- Role、Skill、Tool 类型与基本定义；
- authored/effective instructions、input schema、read-only 等 kind-specific 信息；
- parent、children、uses、dependents 等结构关系；
- presentation、visibility、binding 等编译结果；
- 整棵多根树的稳定结构、摘要和 digest。

用户随后把要求从“数据文本必须分离”修正为更准确的边界：**存储和作者体验可以多样，但框架必须提供统一获取
Node meta 的标准。** 这已经由 Contexture Node Catalog 和 OC `oc.mcp-role-map/2` 第一阶段实现；对应设计和
验证见 [`contexture-node-catalog-and-oc-adoption-implementation-plan.md`](./contexture-node-catalog-and-oc-adoption-implementation-plan.md)。

### 1.2 第二层诉求：框架级开发者观察面

框架还应允许开发者启动只监听 loopback 的 debug 端口，快速查看整棵编译树，而不要求每个上层系统重复制作
调试页面。当前 `CompiledApplication.debug()` 和只读 `CatalogDebugServer` 已经覆盖静态编译图的最小能力。

### 1.3 关键升级：启动后的树仍然变化

随后用户明确指出，真正运行的系统不能假设树在进程启动时冻结：

- Team 只是一个例子，运行中会调整 Role/Skill/Tool 结构；
- Project 也只是一个例子，运行中会调整目录和能力结构；
- Catalog 变化但 Runtime 不变化，会向用户展示一棵无法实际执行的假树；
- Runtime 变化但 Catalog 不变化，会使调试、治理和 UI 落后于实际执行；
- 因而必须统一支持**底层 Node Graph 的动态增删改查**，而不是给某个 Team 模块做特殊热加载。

### 1.4 “反射/热编译”类比中的真实问题

当前树用静态代码和 class 声明。运行中加入节点，看起来像给程序加入新的 class 定义并让它生效。这个类比准确地
指出了两个需要解决的问题，但也容易把实现带向歧途：

1. **定义变化**：新增或修改一个 Role/Skill/Tool 的数据、关系、instructions、schema、binding 配置；
2. **行为变化**：运行时出现此前不存在的可执行工具实现或执行引擎代码。

绝大多数 graph CRUD 只需要解决第一类问题。第二类问题涉及代码信任、ABI、依赖、进程隔离、资源生命周期、
回滚与平台兼容，不能伪装成普通 Node update。框架必须显式区分二者。

### 1.5 最终问题陈述

> Contexture 需要一个语言中立、存储中立、业务中立的动态 Node Graph 标准和 managed runtime：上层能够以
> 原子、可验证、可审计的事务对 Role/Skill/Tool 及关系进行增删改查；框架把候选定义编译成 immutable runtime
> snapshot，在不中断既有请求的前提下版本化激活；Runtime、Catalog、debug 和 watch 对同一个 active revision
> 负责；Python、Go、JavaScript 实现通过相同 conformance contract 表现一致。

## 2. 目标、非目标与不可妥协约束

### 2.1 目标

1. **通用 Node CRUD**：create、read、replace/patch、move/reorder、relate/unrelate、delete；不是 Team 专用 API。
2. **运行时生效**：通过验证的变更无需重启整个业务服务即可供新请求使用。
3. **统一 revision**：Runtime、Catalog、watch、debug、审计 receipt 均能指出自己代表的 graph revision。
4. **原子可见**：消费者只能看到旧 snapshot 或新 snapshot，不能看到变更一半的中间树。
5. **安全失败**：candidate 无效、binding 缺失或预热失败时，active revision 不受影响。
6. **并发正确**：支持 optimistic concurrency、幂等提交、明确的冲突响应与重新基线。
7. **版本固定**：在途请求和长任务有清晰的 revision lease/pin 语义。
8. **跨语言一致**：Python、Go、JavaScript 对合法/非法 graph、digest、diff 和错误码得到相同结论。
9. **可观察与可治理**：能列出 revision、diff、activation 状态、失败原因、依赖影响和回滚记录。
10. **渐进迁移**：不破坏现有静态 Contexture authoring、MCP discovery/invoke 语义和 OC 已落地的 Catalog consumer。

### 2.2 非目标

- 不在 V1 制作跨语言在线 IDE 或任意源码热编译平台；
- 不允许匿名用户通过 debug 端口修改生产 graph；
- 不保证任意第三方 native library 可以在同一进程无损卸载；
- 不把 Team、Project、OC Runtime/Architecture 的业务结构写进 Contexture 核心；
- 不要求所有业务数据变化都触发 graph revision；只有影响 Agent 可见、可导航或可调用表面的变化才进入 graph；
- 不在第一版承诺分布式多 graph 的强原子事务；
- 不用“最终一致”掩盖单个 active graph 内 Runtime 与 Catalog 的不一致；
- 不为了动态性放弃类型、schema、依赖闭包和安全校验。

### 2.3 不可妥协约束

| 约束 | 原因 | 设计后果 |
| --- | --- | --- |
| 业务中立 | Team/Project 只是 graph producer | Core 只认识 Node、edge、binding、revision |
| 存储中立 | 声明可能来自代码、文件、数据库或远程控制面 | 定义 repository 是接口，不固定某种数据库 |
| 语言中立 | Contexture 将有 Python、Go、JavaScript 版本 | 规范以 wire contract 和 conformance 为准 |
| Runtime/Catalog 同源 | 两者分叉会造成错误治理和错误调用 | Catalog 必须从 runtime snapshot 派生 |
| 已激活版本不可变 | 原地修改共享对象会制造竞态和半状态 | change 构建新 snapshot，再原子切换 |
| 稳定身份 | 路径、标题和父节点都会变化 | `node_id` 与 `ref`/path 分离 |
| 显式代码边界 | 动态数据与动态代码风险不同 | binding descriptor 不等于源码字符串 |
| Last-known-good | 热更新失败不能击穿当前服务 | validate/warm 在 activation 前完成 |
| 可审计可回滚 | 这是框架级大变更和治理入口 | revision、actor、reason、diff、receipt 必须持久化 |
| 向后兼容 | 现有静态应用和 host 已经运行 | dynamic host 是新增层，不破坏 immutable kernel |

## 3. 当前实现的事实与差距

### 3.1 Contexture 当前是一次编译、多个只读视图

当前 [`application.py`](../../vendor/contexture/contexture/server/application.py) 中：

- `CompiledApplication` 和 `CompiledDisclosureApplication` 都是 `@dataclass(frozen=True, slots=True)`；
- `server()` 文档明确创建 immutable MCP server；
- `runtime()` 返回建立在同一个 frozen `Index` 上的 host-neutral invocation API；
- `catalog()` 从该 compiled application 生成只读 `NodeCatalog`；
- `debug()` 把这份 catalog 交给 developer UI。

这是一项正确的安全属性，不应简单删除。问题只在于它没有更上层的“构建下一版并切换”的生命周期。

### 3.2 当前 debug server 在构造时冻结 payload

[`debug.py`](../../vendor/contexture/contexture/debug.py) 在 `CatalogDebugServer.__init__` 中立即计算并保存：

- `_payload`；
- `_etag`；
- `_nodes`。

服务运行后没有 mutation route、revision provider 或 watch；这符合第一阶段“一个 immutable catalog 的只读
loopback 调试器”定位，但不等于动态 graph debugger。

### 3.3 OC Role Map 是离线组装物

[`generate_mcp_role_map.py`](../../tools/architecture/generate_mcp_role_map.py) 分别编译 Runtime 与 Architecture
Application，调用框架 `catalog()`，再加上 OC endpoint、Host 和 source extension，生成：

- `cockpit/panel/resources/role-map/current.v2.json`；
- `docs/design/30-interfaces/mcp-role-map.md`。

这已经消除了上层手工遍历 Contexture 内部对象的 trick，但生成时点仍然是离线的。

### 3.4 Panel 的文件重读不是 runtime 热更新

[`role-map.ts`](../../cockpit/panel/src/role-map.ts) 会检查文件 `mtimeMs:size`，在文件变化后重新验证并加载
`current.v2.json`。这意味着 UI 可以看到新生成的 presentation 文件；它并没有替换已经启动的 Contexture
MCP server、`Index` 或 `ApplicationRuntime`。

因此当前系统可能出现：

```text
disk role-map revision B ──> Panel / Architecture UI sees B

running MCP Index revision A ──> discover/open/invoke still executes A
```

这正是本轮必须消除的双真相状态。

### 3.5 当前缺失的框架能力

- 可写的 graph aggregate 与 mutation contract；
- 不依赖 native class identity 的语言中立 Node definition；
- 稳定 `node_id`；
- graph revision、CAS、change set、diff 和事件流；
- candidate compile、binding resolve、resource warm、activation、rollback；
- request/session revision pin 与旧 snapshot 排空；
- Catalog provider/watch 对 active revision 的跟随；
- 跨语言 conformance corpus；
- OC 业务状态到 Contexture graph mutation 的正式 adapter。

## 4. 必须先拆开的三个维度

### 4.1 Authoring、Execution 与 Introspection

| 维度 | 回答的问题 | 典型对象 |
| --- | --- | --- |
| Authoring/Definition | “希望这棵图是什么？” | Graph Definition、ChangeSet、draft revision |
| Execution | “当前请求实际执行哪一版？” | ExecutionPlan、RuntimeSnapshot、revision lease |
| Introspection | “当前/历史版本是什么，为什么？” | NodeCatalog、diff、watch、debug、receipt |

三者必须有同一语义来源，但不能是同一个到处可变的对象。Definition 可写，已发布 Execution Snapshot 不可变，
Introspection 是二者在特定 revision 上的投影。

### 4.2 节点实例、节点类型与可执行实现

| 变化 | 示例 | 是否需要新代码 |
| --- | --- | --- |
| 实例配置 | 修改 Skill instructions、Tool timeout | 否 |
| 结构关系 | 移动 Role、给 Role 增加 Skill、重新排序 | 否 |
| 已知类型实例 | 新增一个绑定到 `http.request/v2` 的 Tool | 否，binding 已注册 |
| 远程能力 | 新增一个指向远程 MCP/RPC endpoint 的 Tool | 本进程不需要 |
| 新 native 实现 | 加入从未安装过的 Go/Python/JS 执行代码 | 是，属于代码部署 |

如果不做这一区分，CRUD API 最终必然夹带源码、依赖安装和任意代码执行。

### 4.3 单 graph 原子性与多 graph 协调

Contexture 核心首先要保证**一个 application graph** 的 revision 原子切换。OC 同时有 Runtime 与 Architecture
两个 application，可以在上层增加 activation group/coordinator，让两个候选先分别 ready 再切换展示入口；但分布式
多进程的“绝对同一时刻切换”涉及共识和故障恢复，不应被假装成普通内存事务，也不应让 OC 的多头结构污染核心。

## 5. 外部系统调研

### 5.1 Node-RED：动态 flow instance，不动态发明 JavaScript 类型

Node-RED 的 flow 是 JSON node 集合，每个 node 有稳定 `id`、`type` 和 `wires`。Admin API 的 `POST /flows`
支持 `full`、`nodes`、`flows`、`reload` 等部署范围；v2 API 使用 `rev`，客户端基于旧 revision 提交会得到 409。
Node implementation 则以 npm module 安装，新增或升级 module 通常伴随 runtime restart。见官方
[Admin API 数据类型](https://nodered.org/docs/api/admin/types)、
[POST /flows](https://nodered.org/docs/api/admin/methods/post/flows/) 和
[Adding nodes](https://nodered.org/docs/user-guide/runtime/adding-nodes)。

可借鉴：

- node instance/configuration 与 node implementation lifecycle 分离；
- graph mutation 使用 revision CAS；
- 可以声明受影响范围，但第一版用 full snapshot 也成立；
- 稳定 ID 是可视编辑、连线和更新的基础。

不能直接照搬：Node-RED 的 flow 和消息执行模型比 Contexture 的 Role/Skill/Tool、渐进披露与长时 Agent session 简单。

### 5.2 Apache NiFi：版本化 flow、异步更新与组件停启

NiFi 把 flow 中的 Processor、Connection、Controller Service 作为可修改资源；应用 versioned flow update 时，
REST API 返回异步 request，并可按需停止 Processor、禁用 service、完成更新后恢复。Processor implementation
通过 Java ServiceLoader/JAR 发现。见官方 [REST API](https://nifi.apache.org/docs/nifi-docs/rest-api/index.html)、
[User Guide](https://nifi.apache.org/docs/nifi-docs/html/user-guide.html) 与
[Developer Guide](https://nifi.apache.org/docs/nifi-docs/html/developer-guide)。

可借鉴：

- graph 更新不是简单 map mutation，而是有资源生命周期的 operation；
- 类型实现预先安装，flow 负责实例化和配置；
- 控制面应暴露 validating/updating/failure 等异步状态。

不能直接照搬：Contexture 可以通过 immutable snapshot 和 request drain 避免为所有结构变化全局 stop；只有 stateful
binding 需要类似 NiFi 的 lifecycle hook。

### 5.3 Kubernetes：动态资源定义、watch、并发控制与 controller 分离

Kubernetes CRD 可以动态注册新的 API resource schema，但 CRD 本身只是结构化数据；实际行为通常由 controller
实现。API 以 `resourceVersion` 做并发控制和 watch continuation，admission 在持久化前执行验证/变更，CRD
version conversion 处理 schema 演进。见官方
[Custom Resources](https://kubernetes.io/docs/concepts/extend-kubernetes/api-extension/custom-resources/)、
[API concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/)、
[CRD versioning](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definition-versioning/)、
[Admission controllers](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/) 和
[Controllers](https://kubernetes.io/docs/concepts/architecture/controller/)。

可借鉴：

- spec/status、desired/observed state 分离；
- resourceVersion/CAS、watch 和过期 cursor 后重新 list；
- schema version、conversion、defaulting、validation 独立；
- 数据/API type 与执行行为 controller 分离。

不能直接照搬：Contexture 不需要重建通用集群 API server；单进程 library host 可以用更窄的 transaction 和
snapshot abstraction。Kubernetes 的 controller 最终一致也不能用来允许同一 active revision 内 Runtime/Catalog 分叉。

### 5.4 Envoy xDS：版本/nonce、ACK/NACK、warming 与 make-before-break

Envoy xDS 协议使用 version 与 nonce 交换配置，通过 ACK/NACK 报告接受或拒绝；资源可先 warming，ADS 用有序流
降低跨资源依赖更新风险，并强调 make-before-break。见官方
[xDS REST and gRPC protocol](https://www.envoyproxy.io/docs/envoy/latest/api-docs/xds_protocol.html)。

可借鉴：

- candidate、accepted、warmed、active 必须是不同状态；
- 新配置失败时保留旧配置；
- 需要传递明确的 rejection detail；
- dependency ordering 和资源预热是 activation 的一部分。

重要反例：xDS 的 ACK 表示资源有效且接收方打算应用，并不总等于资源已经成功进入最终 active 状态；ADS 也不提供
任意资源集合的全局分布式原子事务。Contexture 不应把 `validated=true` 当成 `active=true`。

### 5.5 Open Policy Agent：snapshot/delta bundle、签名与 last-known-good

OPA bundle 支持 snapshot 和 delta，使用 revision、ETag、roots 与签名；bundle 在下载、验证、编译成功后激活，失败时
保留旧 bundle。Discovery 还能动态交付后续配置。见官方
[Bundles](https://www.openpolicyagent.org/docs/management-bundles) 与
[Discovery](https://www.openpolicyagent.org/docs/management-discovery)。

可借鉴：

- 先把 full snapshot 做正确，再优化 delta；
- 内容 digest、签名、范围/roots 和持久化 last-known-good；
- 下载/接收不等于激活。

不能直接照搬：OPA bundle 主要是数据和 policy module，Contexture activation 还要 hydrate tool bindings 和资源。

### 5.6 Terraform：定义到 graph/plan，行为通过版本化进程外协议

Terraform Core 从 configuration 构建 dependency graph，执行 cycle validation 并生成 plan；Provider 不以内嵌 class
注入 Core，而通过版本化 Protobuf/gRPC plugin protocol 在独立进程通信，并暴露资源 schema。见官方
[Dependency graph](https://developer.hashicorp.com/terraform/internals/graph)、
[Plugin protocol](https://developer.hashicorp.com/terraform/plugin/terraform-plugin-protocol)、
[How Terraform works](https://developer.hashicorp.com/terraform/plugin/how-terraform-works) 与
[Provider schemas](https://developer.hashicorp.com/terraform/plugin/framework/handling-data/schemas)。

可借鉴：

- definition → validated graph → executable plan 的明确编译边界；
- implementation 通过版本化协议隔离；
- schema 可以被控制面和 UI 反射。

不能直接照搬：Terraform 是有边界的 plan/apply，不是长期在线、每个请求都要选 active snapshot 的 runtime。

### 5.7 Apache Airflow：代码是 authoring frontend，运行消费序列化表示

Airflow 会解析 Python DAG 并序列化到数据库，Webserver 和 Scheduler 消费序列化 DAG；序列化 schema 有独立版本。
DAG bundle versioning 允许一个 DAG Run 在定义更新后继续绑定其原 bundle version。动态 DAG 官方文档还要求稳定的
生成顺序。见官方
[DAG Serialization](https://airflow.apache.org/docs/apache-airflow/stable/administration-and-deployment/dag-serialization.html)、
[DAG Bundles](https://airflow.apache.org/docs/apache-airflow/stable/administration-and-deployment/dag-bundles.html) 与
[Dynamic DAG Generation](https://airflow.apache.org/docs/apache-airflow/stable/howto/dynamic-dag-generation.html)。

可借鉴：

- Python class/code 可以继续作为 source language，但运行时权威是版本化 IR；
- 长任务必须 pin 创建它的定义版本；
- 同一输入必须产生确定顺序和 digest。

### 5.8 Apache Flink：稳定 operator UID 与有状态升级

Flink savepoint 用稳定 operator UID 映射状态；升级时拓扑和 state schema 必须满足兼容规则，不能把有状态变更当作
任意热替换。见官方 [Savepoints](https://nightlies.apache.org/flink/flink-docs-stable/docs/ops/state/savepoints/) 与
[Upgrading Applications and Flink Versions](https://nightlies.apache.org/flink/flink-docs-stable/docs/ops/upgrading/)。

可借鉴：

- `node_id` 不能由可变路径派生；
- stateful binding 的升级必须声明 migration/compatibility；
- graph CRUD 与状态迁移是相邻但不同的协议。

### 5.9 Erlang/BEAM 与 OSGi：版本共存有效，但 native 热模块非常复杂

BEAM code server 可同时保留 current 与 old 两个 module version，已有 process 可继续运行 old code；继续加载第三版会
触发旧代码清理风险。OSGi 以动态 service registry 和 module lifecycle 支持 bundle 更新，但 stale service reference、
class loader wiring 和 refresh 传播需要严格治理。见官方
[Erlang Code Loading](https://erlang.org/documentation/doc-15.0-rc3/doc/system/code_loading.html)、
[OSGi Service Layer](https://docs.osgi.org/specification/osgi.core/8.0.0/framework.service.html) 与
[OSGi Module Layer](https://docs.osgi.org/specification/osgi.core/8.0.0/framework.module.html)。

可借鉴：

- 新旧版本需要短期共存和有界保留；
- reference/lease 生命周期比“替换全局变量”重要。

不应照搬：两者依赖特定 VM/classloader 语义，无法成为 Go、Python、JavaScript 共同模型。OSGi 的复杂性本身也是反证。

### 5.10 Go 原生 plugin、HashiCorp go-plugin 与 WebAssembly

Go 官方 [`plugin`](https://pkg.go.dev/plugin) 文档列出多项限制：平台支持有限、plugin 不能关闭、race detector 支持差，
且 host/plugin 必须使用完全相同的 toolchain、build tags 和依赖版本。它不适合作为通用热更新基础。

HashiCorp [`go-plugin`](https://github.com/hashicorp/go-plugin) 采用 subprocess + RPC/gRPC，提供 handshake 和协议版本
协商，host 可以监督、替换和终止 plugin process。它更接近 Contexture 新行为扩展需要的故障与版本边界。

WebAssembly Component Model 通过 WIT 定义 imports、exports、types 和 world，可从多种语言生成 binding；但官方仓库仍
将不少部分标为开发中的标准化工作。见官方
[Component Model repository](https://github.com/WebAssembly/component-model)、
[WIT design](https://github.com/WebAssembly/component-model/blob/main/design/mvp/WIT.md) 与
[Bytecode Alliance guide](https://component-model.bytecodealliance.org/design/wit.html)。

结论：V1 用注册 binding 和进程外协议；Wasm 适合作为后续可移植、可沙箱的第三种 binding backend 做原型，不应阻塞
基础 graph/revision/activation 机制。

## 6. 调研对照矩阵

| 系统 | 动态变化的主体 | 行为实现边界 | 并发/版本 | 激活/失败 | 对 Contexture 最重要的证据 |
| --- | --- | --- | --- | --- | --- |
| Node-RED | flow node/config/wires | npm node module | `rev` + 409 | scoped/full deploy | 实例动态图与类型实现分离 |
| NiFi | processors/connections/services | Java extension | versioned flow | async stop/update/start | 更新包含资源生命周期 |
| Kubernetes | API resource/spec | controller | resourceVersion/watch | admission + reconcile | 数据/schema/行为分离 |
| Envoy xDS | proxy resources | Envoy compiled behavior | version/nonce | ACK/NACK/warming | staged activation、LKG |
| OPA | policy/data bundle | OPA engine | revision/ETag | validate then activate | snapshot-first、签名、LKG |
| Terraform | config graph/plan | process plugin | protocol version | plan/apply diagnostics | IR 编译与 plugin protocol |
| Airflow | serialized DAG/bundle | worker/operator code | bundle version | run pins old version | code frontend 与运行 IR 分离 |
| Flink | job topology/state | operator code | operator UID | savepoint/migration | 稳定身份与状态迁移 |
| BEAM | module version | VM code server | current/old | bounded coexistence | revision lease/排空 |
| OSGi | bundle/service registry | classloader/module | bundle version | refresh/lifecycle | native hot module 的复杂性 |
| go-plugin | RPC capability | supervised process | handshake/protocol | restart/kill process | 跨版本、可隔离行为扩展 |
| Wasm Component | typed component | sandboxed module | WIT world/version | engine-defined | 未来跨语言 executable binding |

跨系统最稳定的共同模式不是“动态 class”，而是：**版本化声明 + 稳定身份 + 校验/编译 + immutable active snapshot +
显式行为边界 + last-known-good + 运行版本固定。**

## 7. 候选路线与评估

### 7.1 路线 A：直接让 native Node class 可变并热加载代码

做法：Python 动态 import/class，JavaScript module cache/eval，Go `plugin.Open`，Node 对象原地增删改。

优点：短期看似贴近现有代码；Python demo 很快。

致命问题：

- 三种语言没有共同 unload、ABI、dependency isolation 和 failure semantics；
- 原地 mutation 使在途请求读到混合状态；
- class identity、序列化和跨进程恢复困难；
- 任意代码入口扩大供应链和远程执行风险；
- Go 官方 plugin 的限制直接否定通用性。

**建议：否决为框架主架构。** 仅允许语言 adapter 内部用 class 构建 definition。

### 7.2 路线 B：版本化 Graph IR + 注册 binding + immutable snapshot

做法：所有 frontend lower 到语言中立 definition；transaction 构建 candidate；compiler 解析并生成 execution plan；
binding registry 只接受已知实现；atomic activation 切换 active snapshot。

优点：

- 同时满足跨语言、回滚、并发、Catalog 同源；
- 保留现有 immutable kernel；
- 能按风险把 graph update 与 code deployment 分离；
- 最接近被多个成熟系统共同证明的模式。

代价：需要设计 IR、compiler contract、revision store、lease 和 conformance；不是一个小 patch。

**建议：作为主架构假设进入原型。**

### 7.3 路线 C：所有行为一律进程外 plugin/RPC

优点：语言中立、故障隔离、可升级、可终止。

问题：本地简单工具也要承担序列化、进程和运维成本；Role/Skill 等纯定义节点没有必要进程外。

**建议：作为 binding backend，不作为整个 graph model。**

### 7.4 路线 D：全部行为统一为 Wasm Component

优点：潜在的强 sandbox、可移植 ABI 和多语言 component。

问题：生态和标准仍在演进；Python/JS host integration、async、network/secret capability、调试和长期兼容都需要实证；
无法替代 graph transaction 语义。

**建议：研究型 backend，不作为 V1 前置条件。**

### 7.5 路线 E：每次变化重启整个应用

优点：实现简单，代码边界清晰。

问题：不满足用户已确认的运行时 Node CRUD；长任务、可用性和高频业务结构变化成本过高。

**建议：保留为 native code upgrade 的安全 fallback，不作为 definition update 主路径。**

### 7.6 评价汇总

| 路线 | 跨语言 | 原子一致 | 可回滚 | 任意新代码 | 安全/隔离 | V1 适配度 |
| --- | --- | --- | --- | --- | --- | --- |
| A native 热 class | 差 | 差 | 差 | 强 | 差 | 否决 |
| B versioned IR/snapshot | 强 | 强 | 强 | 需 binding backend | 强 | **推荐** |
| C 全进程外 | 强 | 中 | 强 | 强 | 强 | 局部采用 |
| D Wasm-only | 潜在强 | 中 | 强 | 强 | 潜在强 | 过早 |
| E 全量重启 | 强 | 强 | 强 | 强 | 强 | 仅 fallback |

## 8. 推荐参考模型（待评审假设）

### 8.1 核心对象与责任

| 对象 | 可变性 | 责任 |
| --- | --- | --- |
| `NodeSpec` | draft 内可变 | Role/Skill/Tool 的语言中立内在定义 |
| `GraphDefinition` | 通过事务产生新版本 | nodes、containment、uses、roots、ordering |
| `GraphChangeSet` | 不可变命令 | 一次意图完整的 create/update/move/relate/delete 集合 |
| `GraphRevision` | 不可变 | definition snapshot、parent revision、digest、audit meta |
| `ExecutionPlan` | 不可变 | 已解析 ref、dependency、schema、binding descriptor |
| `RuntimeSnapshot` | 不可变 | plan + hydrated binding/resource handles + catalog projection |
| `GraphHost` | 受控可变 | candidate lifecycle、active pointer、lease、rollback |
| `BindingRegistry` | 管理型 | binding ID/version 到实现 factory/remote/component 的解析 |
| `NodeCatalog` | 不可变投影 | 某一 revision 的标准反射视图 |
| `GraphEventStream` | append-only | revision、activation、rollback、compaction/watch |

`ContextNode` 可以继续存在于 Python authoring API，但不承担 repository、transaction、activation 或完整 meta 组装。CRUD
属于 `GraphHost`/`GraphRepository` 聚合，因为任何单 Node 修改都可能影响依赖闭包、路径、排序和运行资源。

### 8.2 稳定身份与可变定位

建议强制分离：

```text
node_id       = "01J..."             # 稳定、不可复用的逻辑身份
ref           = "team/researcher"    # 某个 revision 内解析出的可读路径
name          = "researcher"         # 可修改局部名称
parent_id     = "01H..."             # containment relation
ordinal       = 3                     # 同级确定顺序
```

规则：

- rename/move 不改变 `node_id`；
- delete 后同一 ID 不得代表另一语义节点；
- `ref` 在一个 revision 内唯一，由 compiler 确定性计算；
- 外部长期引用优先使用 `node_id`，人类和 prompt 可使用 `ref`；
- alias/redirect 是否需要是独立决策，不能让旧 ref 静默指向错误节点；
- ordering 是显式数据并参与 canonical digest，避免不同语言 map iteration 导致漂移。

### 8.3 语言中立 NodeSpec

概念结构如下，字段名不是最终 schema：

```json
{
  "schema_version": "contexture.graph/v1alpha1",
  "node_id": "01J...",
  "kind": "tool",
  "name": "search",
  "description": "Search the approved corpus.",
  "definition": {
    "input_schema": {"type": "object"},
    "read_only": true,
    "binding": {
      "kind": "registered",
      "id": "oc.search",
      "version": "2"
    }
  },
  "extensions": {}
}
```

Role/Skill/Tool 使用 discriminated union，不能退化成一大包任意 JSON。`extensions` 必须命名空间化、有限额，并且不能
改写 core semantics。instructions 是普通 UTF-8 文本；secret 只允许引用 secret handle，不能进入 Catalog 或 digest payload。

### 8.4 事务而非逐字段远程写

推荐逻辑接口：

```text
apply(change_set, expected_active_revision, idempotency_key)
  -> CandidateReceipt

validate(candidate_revision)
  -> ValidationReport

activate(candidate_revision, expected_active_revision)
  -> ActivationReceipt

rollback(target_revision, expected_active_revision)
  -> ActivationReceipt
```

一个 change set 可原子包含 Tool 创建、Skill 创建、Role binding 和旧节点退役。不要让客户端按顺序调用四个 CRUD endpoint
并在第二步失败后留下半棵树。HTTP/gRPC/MCP 只是 adapter；核心合同是 transaction，不强制某种 transport。

推荐使用 typed operation，而不是直接把 RFC 6902 JSON Patch 暴露为唯一领域 API：

- `create_node`；
- `replace_node` 或受 schema 约束的 `patch_node`；
- `move_node` / `reorder_node`；
- `add_dependency` / `remove_dependency`；
- `delete_node`（必须明确 reject/cascade closure，默认不隐式 cascade）。

每次提交携带 `expected_active_revision`。不匹配时返回稳定 conflict code、当前 revision 和可机器读取的 rebase hint；
同一 `idempotency_key` 重试不得生成两个 revision。

### 8.5 编译与校验管线

建议顺序：

```text
1. Decode / schema version check
2. Defaulting and canonical normalization
3. Identity, name, ref and ordering validation
4. Containment validation (roots, parent kind, no cycle)
5. Dependency validation (target exists, permitted edge, no forbidden cycle)
6. Kind-specific validation (instructions, input schema, read_only, etc.)
7. Binding resolution and ABI/protocol compatibility
8. Security/policy admission
9. Deterministic ExecutionPlan compilation
10. Resource warm / health probe
11. RuntimeSnapshot + Catalog projection construction
12. Ready-to-activate receipt
```

结构 compiler 必须是尽量纯的确定性函数；resource warm 是有副作用的 prepare 阶段。二者的错误类型不能混在一条字符串里。

### 8.6 Activation 状态机

```text
Draft
  └─> Validating
        ├─> Rejected
        └─> Validated
              └─> Preparing
                    ├─> Failed
                    └─> Ready
                          └─> Active
                                ├─> Superseded -> Draining -> Retired
                                └─> RolledBack
```

最低要求：

- `Validated` 不能对外声称已经生效；
- 只有 `Ready` 可以参与 CAS activation；
- activation 是单 graph 内 atomic pointer swap；
- active pointer 持久化成功与进程内切换的先后顺序必须在 ADR 中明确，能从崩溃中恢复；
- prepare 失败清理 candidate 资源，不触碰 active；
- rollback 本质上是把一个兼容的历史 snapshot 重新激活，仍要记录新 receipt；
- 历史 retention 与 in-flight lease 协调，不能删掉仍在执行的 snapshot。

### 8.7 Runtime 请求与长任务的 revision 语义

每个入口在开始时获取一次 active `RuntimeSnapshot` lease：

```text
request R1 starts -> pins revision 41
revision 42 activates
request R2 starts -> pins revision 42
R1 completes against 41 -> releases lease
revision 41 drains -> resources close -> eligible for retention cleanup
```

这样无需在共享 `Index` 上加细粒度锁，也不会在一次 discover/open/invoke 过程中混用两个版本。对于跨多个用户回合的 Agent
session，需要产品明确选择：

- 每个独立 MCP request 固定 revision；或
- 整个 run/session 固定 revision；或
- 在安全边界显式 upgrade 并向 Host 返回 revision change。

默认建议：单次 invoke/run 固定；普通 discovery request 固定；长 session 的 upgrade 由 Host 显式决定。不能悄悄升级。

### 8.8 Catalog、watch 与 debug

`RuntimeSnapshot` 应同时持有或可确定性生成该 revision 的 `NodeCatalogSnapshot`：

```text
active runtime revision: 42
catalog.graph_revision: 42
catalog.execution_digest: sha256:...
```

读取接口至少支持：

- active snapshot；
- 指定 retained revision；
- revision diff；
- watch（先 snapshot，后按 sequence 交付事件）；
- candidate validation/activation status；
- node impact（dependents、binding、in-flight leases）。

watch cursor 过旧或 event log compacted 时必须返回明确 `resync_required`，消费者重新抓完整 snapshot；不要假装 delta 永远可靠。
Debug UI 改为消费 `GraphHost` provider，而不是构造时缓存一个 catalog。写操作应由独立、鉴权的 control plane 提供；
loopback debug 默认仍只读，避免“为了方便”变成无审计生产后门。

MCP/Host 还存在另一层缓存。Contexture 当前用稳定 gateway tool 暴露内部 discover/open/invoke，至少应让 discovery/open 结果带
`graph_revision`，并要求 Host 以 revision 隔离缓存；active revision 变化时，通过 Contexture watch 或 host adapter 使旧导航失效。
如果某种 surface 把 Node 直接映射成 MCP tool、prompt 或 resource，则必须声明并发送对应的 list-change 信号。MCP 官方
[Tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)、
[Prompts](https://modelcontextprotocol.io/specification/2025-11-25/server/prompts) 和
[Resources](https://modelcontextprotocol.io/specification/2025-11-25/server/resources) 都定义了 `listChanged` capability；具体推送方式还要按
协商的 MCP protocol revision 实现，不能把某一版 transport 的 notification 行为硬编码进 graph core。否则 server 已经激活新 graph，
Agent 仍可能长期使用 Host 缓存的旧能力列表。

### 8.9 Binding 模型

建议至少定义三种 backend：

1. `registered`：进程内已安装 factory，以稳定 binding ID + version 解析；
2. `remote`：MCP/gRPC/HTTP 等版本化远程 endpoint，带认证引用和 health policy；
3. `component`：未来可选的 Wasm Component/WIT backend。

明确禁止把 `eval_source`、任意 shell command 或 pickle/object blob 作为标准 binding。新的 native implementation 通过正常发布
安装，或由 supervisor 启动新 plugin process；随后 graph revision 才引用它。这样“部署代码”和“激活 graph”可以分别失败和回滚。

### 8.10 Stateful binding

大部分 Role/Skill/Tool definition 应无状态；但连接池、队列 consumer 或长连接 tool 不是。binding factory 需要有界 lifecycle：

```text
prepare(candidate_context) -> PreparedBinding
health() -> Ready | Failed
activate()                  # 可选；必须幂等
drain(deadline)
close()
```

若新旧 revision 引用相同、声明可共享的 binding，runtime 可引用计数复用；否则 make-before-break。涉及持久状态 schema 变化时，
必须有显式 compatibility/migration contract，不能由普通 `patch_node` 偷渡。

### 8.11 多副本部署

单进程 `active` pointer 可以有清晰的原子切换点；多个进程、机器或 region 不存在不付出共识代价的“同一纳秒全局切换”。框架必须
区分本地 correctness 与 fleet rollout：

```text
Authoritative revision store / control plane
                │ publish signed candidate N
       ┌────────┼────────┐
       ▼        ▼        ▼
   replica A  replica B  replica C
   prepare    prepare    prepare
   observed   observed   observed
                │ rollout policy
                ▼
       router / coordinator advances traffic
```

- 每个 replica 内仍满足 Runtime/Catalog 同 revision、request lease 和 last-known-good；
- control plane 分别记录 desired revision 与各 replica observed/prepared/active revision，不能用一个 `active=true` 掩盖 rollout；
- rollout policy 可以是 all-ready、quorum、canary 或分批，但必须由 deployment adapter 显式选择；
- session/request 若跨 replica，需要 revision-aware routing 或 session affinity，避免第二跳落到没有该 revision 的实例；
- list-change/watch 事件需通过共享 event bus 扇出，不能只发进程内通知；
- 某 replica NACK/prepare failure 时，coordinator 按策略停止、回滚或隔离，不能让它谎报新 Catalog；
- Contexture core 定义 local host 和 rollout observation contract，具体共识、服务发现和流量路由交给部署层。

Envoy xDS 证明了版本化分发、ACK/NACK 和 warming 的价值，也同时提醒：控制面接收 ACK 不自动等于整个 fleet 已经原子切到新版本。
首版原型可以只承诺单进程；生产设计必须在接口中为 observed revision 和多副本 event bus 留出位置。

## 9. 跨语言标准应该落在哪里

### 9.1 共同规范

三种实现应共同拥有：

- versioned JSON Schema 或同等精度的 IDL；
- canonical JSON 规则（UTF-8、key order、number、null、array order、Unicode normalization）；
- digest 计算范围；
- Node kind 与 edge legality 表；
- transaction、CAS、idempotency 和状态机语义；
- stable error code 与 JSON pointer/node ID location；
- snapshot/watch/diff/receipt wire examples；
- conformance fixture 与 expected result；
- protocol/schema compatibility matrix。

### 9.2 不应强求共同的部分

- Python dataclass、Go struct、TypeScript class 的内部形状；
- concurrency primitive（RCU pointer、atomic.Value、lock 等）；
- storage engine；
- HTTP framework；
- in-process binding factory 的 native interface。

### 9.3 Reference implementation 与 conformance

建议先以 Python 现有 compiler 语义为 reference，但规范不能写成“与 Python 输出相同”这种循环定义。建立语言无关 corpus：

- 合法 graph → canonical snapshot、digest、resolved refs、catalog；
- 非法 graph → 稳定 error code 和 location；
- change set → expected next revision/diff；
- 并发 stale revision → conflict；
- activation failure → active revision 不变；
- rename/move → node ID 不变、ref 改变；
- watch gap → resync；
- old request + new activation → 两个版本都正确完成。

Go/JS 实现只有通过同一 corpus、property tests 和跨实现 round-trip 后，才能声称兼容。

## 10. 存储、日志与权威边界

用户已经修正了一个重要观点：**不需要强制“数据文本分离标准”，需要的是统一访问和运行语义。** 因此框架定义
repository port，而不是指定 YAML、Git 或 PostgreSQL：

```text
GraphRepository
  load_active(graph_id)
  load_revision(graph_id, revision)
  append_candidate(change_set, expected_revision, idempotency_key)
  mark_prepared(revision, receipt)
  compare_and_activate(expected_revision, candidate_revision)
  append_event(event)
```

可提供：

- in-memory adapter：测试和 embedded application；
- file/snapshot adapter：本地开发；
- durable database adapter：生产；
- remote control-plane adapter：多实例部署。

最低持久数据包括 canonical definition snapshot（或可重放日志 + checkpoint）、parent revision、digest、actor、reason、时间、
validation/prepare/activation receipt。日志用于审计和 watch，不应要求从创世事件无限重放才能启动；定期 snapshot/compaction 必须有正式语义。

业务数据库仍是 Team、Project 等事实的 owner。业务 controller 把“影响 Agent surface 的业务变化”投影成 Contexture change set；
Contexture 不反向吞并整个业务模型。

## 11. One Creator 的适配方向

### 11.1 目标责任边界

| 层 | Contexture | One Creator |
| --- | --- | --- |
| Node/edge/revision semantics | 拥有 | 消费 |
| compile/validate/activate/lease | 拥有 | 配置和承载 |
| Catalog/watch/debug contract | 拥有 | 聚合并展示 |
| Runtime/Architecture 两个 application | 不感知业务含义 | 拥有 |
| Team/Profile/Hand/Project 事实 | 不拥有 | 拥有 |
| endpoint/source/owner/classification extension | extension contract | 拥有值与权限 |
| Cockpit UX/ACL/audit workflow | 不拥有 | 拥有 |

### 11.2 当前静态链路的演进

当前：

```text
Python declaration -> compile -> catalog -> current.v2.json -> Panel/UI
                         └──────> long-running MCP server (separate frozen object)
```

目标：

```text
OC business/controller or Python seed
               │
               ▼
Contexture GraphHost candidate -> compile/prepare -> activate revision N
                                      │
                  ┌───────────────────┴───────────────────┐
                  ▼                                       ▼
        MCP Runtime snapshot N                    Catalog/watch snapshot N
                                                          │
                                                          ▼
                                                   OC projection + Panel/UI
```

`oc.mcp-role-map/2` 仍可作为 OC 聚合 envelope，但必须增加明确的 per-surface graph revision/digest，并从 live host 或其持久
active snapshot 组装。`current.v2.json` 可保留为 CI/release fixture 和离线证据，不应继续充当运行中 Runtime 的独立权威。

### 11.3 Team 和 Project 如何使用，而不污染框架

- Team 管理逻辑决定何时新增 Role、修改 Skill、绑定 Tool，然后提交通用 change set；
- Project 模块决定何时其业务目录应投影成可导航 Node；
- 两者都不能直接修改 `Index` 或 `NodeCatalog`；
- 业务写入成功与 graph activation 的一致性需要 outbox/reconcile 或显式 workflow，不能靠两个无事务 API 的顺序调用；
- graph activation receipt 回写业务侧 observed status，使 UI 能区分 desired、preparing、active、failed；
- 业务删除默认先检查 Contexture dependents 和 in-flight leases，再决定 disable/drain/delete。

### 11.4 Runtime 与 Architecture 的协调

近期可让两个 application 各自独立 version，并在 OC envelope 中同时披露：

```json
{
  "surface": "runtime",
  "graph_revision": "42",
  "content_digest": "sha256:..."
}
```

如果某个业务 change 必须让两个 surface 同时发布，OC coordinator 可实现 activation group：先分别 prepare，全部 Ready 后以
group receipt 切换路由/展示；任一失败则不发起切换。是否需要跨进程强一致必须由真实部署拓扑和故障测试决定，不能在 Contexture
V1 先承诺不可实现的“全局瞬时原子”。

### 11.5 迁移兼容

- 现有 `Contexture(...).compile().server()` 路径继续工作，等价于只含 revision 1 的静态 host；
- 现有 `compiled.catalog()` 继续表示该 immutable compiled object；
- 新增 managed API，例如概念上的 `ContextureHost.from_definition(...)`，而不是改变旧方法的返回语义；
- OC 先 shadow 生成 live catalog 与 `current.v2.json` 做逐节点零差异，再切 Panel authority；
- 第一个动态 producer 应选择低风险结构变化，不能直接从 Tool code hot loading 开始。

## 12. 一致性、并发与故障语义

### 12.1 必须写入规范的不变量

1. active revision 任一时刻至多一个；
2. active revision 必然有成功 validation 和 preparation receipt；
3. Runtime 和 Catalog 报告相同 active graph revision；
4. 一个 request 只使用一个 RuntimeSnapshot；
5. stale `expected_revision` 不能覆盖新 revision；
6. 相同 idempotency key + 相同 payload 得到相同结果；不同 payload 必须冲突；
7. candidate failure 不改变 active；
8. 被 lease 的 snapshot 不关闭其独占资源；
9. digest 相同的 canonical definition 在各语言得到相同 compiler-visible 结果；
10. secret material 不出现在 catalog、event、digest input 或错误信息中。

### 12.2 故障表

| 故障 | 期望行为 |
| --- | --- |
| schema/graph validation 失败 | candidate rejected，active 不变，结构化 diagnostics |
| binding 找不到/版本不兼容 | prepare 失败，active 不变 |
| resource health 超时 | candidate failed/可重试，active 不变 |
| activation CAS 冲突 | 不切换，客户端基于新 active rebase |
| 进程在 prepare 中崩溃 | 恢复后清理 orphan candidate/resource |
| 进程在 activation 边界崩溃 | repository 能判定唯一 active，并重建 snapshot |
| watcher 断线/落后 | 从 cursor 续传；已 compact 则完整 resync |
| old request 超过 drain deadline | policy 决定继续、取消或隔离；不得静默切换 revision |
| remote binding 失联 | 按 binding health/circuit policy 处理，不自动改 graph |
| rollback 目标不再兼容环境 | rollback prepare 失败，当前 active 保持 |

### 12.3 增量编译不是第一优先级

Node-RED 支持 scoped deploy、OPA 支持 delta，但二者都显示 delta 会扩大语义复杂度。V1 应先以 full definition snapshot 编译得到
正确、确定的结果；在真实 profile 证明性能不足后，再根据 changed node + dependency closure 做增量 prepare。对外 revision/transaction
合同不应依赖内部是否全量编译。

### 12.4 一致性承诺必须带 scope

“Runtime 与 Catalog 同 revision”应解释为同一个 `graph_id + replica/serving endpoint` 上的强不变量。控制面 Catalog 可以展示 fleet
desired revision，但必须同时展示每个 serving target 的 observed revision；它不能把尚未完成的 rollout 呈现成已经全局生效。若产品
要求一次会话跨实例仍保持 revision，则路由层必须把 revision lease 变成可路由信息，或者把会话固定在拥有该 snapshot 的实例。

## 13. 安全与治理

动态 graph 是新的高权限控制面，最低安全要求包括：

- mutation 与只读 catalog 分端点、分 capability、分审计；
- actor、tenant/application scope、reason、request ID、base/candidate digest 完整记录；
- kind-specific admission policy，例如谁能修改 system Role、谁能绑定 write Tool；
- instructions、description 和 schema 的大小、编码、递归深度与危险内容限制；
- binding allowlist、protocol/version allowlist、endpoint egress policy；
- secret 只以引用存在，解析发生在受权 binding context；
- signed bundle/plugin provenance 与 dependency/SBOM policy；
- remote/plugin/Wasm capability 最小化，禁止默认继承 host 文件系统和环境变量；
- candidate 数量、编译 CPU/内存、watch backlog 和历史 retention 限额；
- Catalog 按 view/authority 做 redaction，不能因“透明”向所有用户泄露 system prompt、schema 或内部 endpoint；
- rollback 仍需授权和审计，不能成为绕过新 admission policy 的后门。

Debug server 保持 loopback-only、read-only 是合理默认；如未来提供开发者 mutation console，应连接正式 control API，而不是在 debug
adapter 内复制一套无审计写路径。

## 14. 主要风险与反模式

| 风险/反模式 | 后果 | 规避 |
| --- | --- | --- |
| 把 Node CRUD 放到每个 Node 对象 | 无法原子维护父子、依赖、路径和排序 | graph transaction aggregate |
| 原地修改 active `Index` | 在途请求看到混合状态，锁复杂 | immutable snapshot + atomic swap |
| 用 path 充当 identity | move/rename 后引用和状态丢失 | stable `node_id` |
| Catalog 自己轮询文件 | UI 与 Runtime 分叉 | 从 active runtime snapshot 派生 |
| 直接跨语言热 class | ABI/unload/security 不一致 | IR + registered/remote binding |
| 把 arbitrary code 放进 JSON | 远程代码执行和供应链灾难 | binding ID/protocol，代码独立部署 |
| 只有 `updated=true` | 无法区分接收、验证、预热、激活 | 完整状态与 receipt |
| 每个 CRUD 一次提交 | 中途失败留下半结构 | atomic change set |
| 默认级联删除 | 静默破坏 dependents | 默认 reject，显式 impact/closure |
| 先做 delta/incremental | 复杂度掩盖正确性 | snapshot-first |
| 业务实例变化都编译 graph | revision 风暴和无意义 churn | 只投影 agent surface 变化 |
| 在 core 硬编码 OC forest | 框架失去通用性 | 单 application host + 上层 group |
| 永久保留所有 snapshot 资源 | 泄漏和不可运营 | lease、drain、retention policy |
| 只测最终 JSON | 并发/崩溃边界无保障 | state-machine、fault-injection、conformance |

## 15. 仍需高级评审作出的决策

以下问题本文不假装已经决定：

1. `GraphDefinition` 的正式 IDL 选择 JSON Schema、Protobuf 还是双层合同；
2. stable `node_id` 采用 UUIDv7、ULID 还是调用方命名 ID，以及跨环境 promotion 规则；
3. ref rename 是否保留 alias、保留多久、alias 是否进入 digest；
4. Role/Skill/Tool 的 containment 与 `uses` 边允许矩阵是否完全沿用当前 Index；
5. Tool schema、Prompt、Resource、Channel 是否全部成为 Node，还是保持 application-level attachment；
6. transaction 是独立 validate/activate 两步，还是提供默认 auto-activate convenience；
7. active pointer 的 durable commit 与进程内 swap 如何实现 crash consistency；
8. session/run/request 中哪一级默认 pin revision；最大 drain deadline 如何配置；
9. stateful binding 的 share/migrate contract 放入 core 还是 extension；
10. control plane transport 首版是否只做 library API，何时标准化 HTTP/gRPC/MCP；
11. watch event 是只发 revision pointer/diff，还是发完整 typed operations；
12. Catalog 如何在不同 authority 下 redaction，同时保持 digest 可解释；
13. OC Runtime/Architecture 是否有真实的跨进程原子要求，还是 group readiness + 路由切换足够；
14. `current.v2.json` 在 live migration 后保留为 release artifact、缓存还是完全退出运行链；
15. Go/JS 版本是独立 compiler，还是短期调用 reference compiler service；
16. Wasm Component backend 的业务价值是否足以承担其生态成熟度风险。

## 16. 正式 ADR 前的原型与实施研究计划

### Phase 0：冻结规范问题，不改生产 runtime

交付：

- `graph/v1alpha1` NodeSpec/edge/change-set/snapshot/receipt schema；
- identity、ordering、canonicalization、digest、error code 规范；
- 至少 30 组合法/非法 golden fixture；
- 当前静态 Contexture graph 导出为 definition 后逐节点等价证明。

否决门：如果无法无损表达当前 Role/Skill/Tool、disclosure、presentation 和 binding，不进入下一阶段。

### Phase 1：单进程 Python managed host

只做 in-memory repository、full snapshot compile、registered binding、CAS activation、request lease、Catalog 同 revision。

必须演示：

1. 服务不停机新增/修改/移动/删除 Node；
2. invalid candidate 不影响 active；
3. activation 瞬间并发请求分别完整看到 old/new；
4. old request 完成后资源才 drain；
5. Catalog/debug/watch 与 invocation 报告相同 revision；
6. rollback 恢复旧行为；
7. static API 回归零变化。

### Phase 2：持久化与崩溃恢复

- durable repository adapter；
- activation 边界 fault injection；
- idempotent retry；
- event compaction/resync；
- resource prepare orphan cleanup；
- last-known-good 冷启动恢复。

否决门：任一注入点能产生两个 active、无 active 或 Runtime/Catalog revision 分叉，就不能进入 OC live adoption。

### Phase 3：跨语言 conformance spike

Go 和 JavaScript 至少实现 schema decode、canonicalize、structural validate、digest 与 fixture runner；并对同一 snapshot 得到与 Python
一致的结果。另做 remote binding protocol spike，证明版本 handshake、timeout、cancel、health 和 process replacement。

不要在这一步要求三种语言都完成生产 runtime；先证明标准不是 Python object model 的伪装。

### Phase 4：OC shadow adoption

- 用 managed host 同时生成 live Catalog 和现有 `current.v2.json`；
- Panel shadow 比较 graph revision、node identity、tree、schema、instructions；
- 加入一个低风险动态 producer；
- 监控 revision churn、compile/warm latency、watch lag、lease duration、failure rate；
- 达到约定观测窗口后，才把 UI authority 切到 live endpoint。

### Phase 5：受控行为扩展

先 remote subprocess/plugin，后评估 Wasm。任何 native code 新版本仍通过部署系统发布，不通过 graph CRUD 上传。

## 17. 架构评审与验收门槛

明天的高级模型评审不应只回答“方案看起来是否优雅”，而应逐项给出证据：

### 17.1 正确性

- 是否存在清晰的 linearization point；
- Runtime/Catalog 是否能在所有失败点维持同 revision；
- request/session pin 和 resource lifecycle 是否闭合；
- stable identity、move、delete、rollback 是否无歧义；
- crash recovery 是否有唯一 active authority。

### 17.2 通用性

- 模型是否真正不知道 Team/Project/OC；
- 是否允许代码、数据库、远程 controller 等多种 authoring/storage；
- 是否能被 Go/JS 不依赖 Python class 语义地实现；
- 是否把动态 definition 与动态 implementation 明确分层。

### 17.3 安全与运营

- mutation authority、audit、secret、binding trust 是否完备；
- failed candidate 是否 last-known-good；
- watch、history、lease、resource 是否可有界运营；
- debug convenience 是否不会成为控制面后门。

### 17.4 迁移风险

- 是否保留 immutable static API；
- 是否可以 shadow compare 后逐步切换；
- OC 是否避免新的双真相；
- 回滚是否包括数据 schema、runtime snapshot 和 UI consumer。

### 17.5 性能

不要先拍脑袋设绝对 SLO，但原型必须测量并给出容量模型：node/edge 数、compile p50/p95、prepare p95、activation pause、
snapshot 内存、并发 lease 数、watch fan-out、revision churn。若 full compile 不满足真实工作负载，再设计 incremental compiler，并证明
增量结果与 full compile digest 等价。

## 18. 来源与证据索引

### 18.1 当前仓库

- [Contexture Node Catalog 与 OC Role Map 演进实施计划](./contexture-node-catalog-and-oc-adoption-implementation-plan.md)
- [Contexture compiled node introspection design](../../vendor/contexture/docs/10-compiled-node-introspection-design.md)
- [Compiled Application](../../vendor/contexture/contexture/server/application.py)
- [Node Catalog introspection](../../vendor/contexture/contexture/introspection.py)
- [Catalog debug server](../../vendor/contexture/contexture/debug.py)
- [OC Role Map generator](../../tools/architecture/generate_mcp_role_map.py)
- [Panel Role Map loader](../../cockpit/panel/src/role-map.ts)
- [MCP Role Map generated design](../design/30-interfaces/mcp-role-map.md)

### 18.2 外部官方资料

- Node-RED: [Admin API types](https://nodered.org/docs/api/admin/types), [POST /flows](https://nodered.org/docs/api/admin/methods/post/flows/), [Adding nodes](https://nodered.org/docs/user-guide/runtime/adding-nodes)
- Apache NiFi: [REST API](https://nifi.apache.org/docs/nifi-docs/rest-api/index.html), [User Guide](https://nifi.apache.org/docs/nifi-docs/html/user-guide.html), [Developer Guide](https://nifi.apache.org/docs/nifi-docs/html/developer-guide)
- Kubernetes: [Custom Resources](https://kubernetes.io/docs/concepts/extend-kubernetes/api-extension/custom-resources/), [API concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/), [CRD versioning](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definition-versioning/), [Admission](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/), [Controllers](https://kubernetes.io/docs/concepts/architecture/controller/)
- Envoy: [xDS protocol](https://www.envoyproxy.io/docs/envoy/latest/api-docs/xds_protocol.html)
- Open Policy Agent: [Bundles](https://www.openpolicyagent.org/docs/management-bundles), [Discovery](https://www.openpolicyagent.org/docs/management-discovery)
- Terraform: [Dependency graph](https://developer.hashicorp.com/terraform/internals/graph), [Plugin protocol](https://developer.hashicorp.com/terraform/plugin/terraform-plugin-protocol), [How Terraform works](https://developer.hashicorp.com/terraform/plugin/how-terraform-works), [Provider schemas](https://developer.hashicorp.com/terraform/plugin/framework/handling-data/schemas)
- Apache Airflow: [DAG Serialization](https://airflow.apache.org/docs/apache-airflow/stable/administration-and-deployment/dag-serialization.html), [DAG Bundles](https://airflow.apache.org/docs/apache-airflow/stable/administration-and-deployment/dag-bundles.html), [Dynamic DAG Generation](https://airflow.apache.org/docs/apache-airflow/stable/howto/dynamic-dag-generation.html)
- Apache Flink: [Savepoints](https://nightlies.apache.org/flink/flink-docs-stable/docs/ops/state/savepoints/), [Upgrading Applications](https://nightlies.apache.org/flink/flink-docs-stable/docs/ops/upgrading/)
- Erlang/OTP: [Code Loading](https://erlang.org/documentation/doc-15.0-rc3/doc/system/code_loading.html)
- OSGi: [Service Layer](https://docs.osgi.org/specification/osgi.core/8.0.0/framework.service.html), [Module Layer](https://docs.osgi.org/specification/osgi.core/8.0.0/framework.module.html)
- Go: [plugin package](https://pkg.go.dev/plugin)
- HashiCorp: [go-plugin](https://github.com/hashicorp/go-plugin), [go-plugin internals](https://github.com/hashicorp/go-plugin/blob/main/docs/internals.md)
- WebAssembly: [Component Model](https://github.com/WebAssembly/component-model), [WIT design](https://github.com/WebAssembly/component-model/blob/main/design/mvp/WIT.md), [Component Model guide](https://component-model.bytecodealliance.org/design/wit.html)
- Model Context Protocol: [Tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools), [Prompts](https://modelcontextprotocol.io/specification/2025-11-25/server/prompts), [Resources](https://modelcontextprotocol.io/specification/2025-11-25/server/resources), [draft changelog](https://modelcontextprotocol.io/specification/draft/changelog)

## 19. 给最终决策者的结论

用户对问题的判断是正确的：Node 动态增删改查是比 Team、Project 或 Catalog 更底层、更通用的能力；如果每个上层系统各自维护
一份可编辑树，Contexture 就不再是执行与导航的共同框架。

但“底层能力”不等于“让底层对象处处可变”，也不等于“跨语言动态 class”。成熟系统的共同经验恰恰是用稳定、版本化、可验证的
声明表示变化，用不可变 snapshot 承载执行，用明确的协议隔离新行为实现，再通过 activation、lease 和 last-known-good 管理变化。

因此本文建议最终评审优先验证以下核心命题：

> **保留 Contexture immutable kernel；新增语言中立 Graph Definition 与 managed GraphHost；以 transaction 产生 candidate revision，
> 编译和预热为 immutable RuntimeSnapshot，再原子激活；NodeCatalog 从同一 snapshot 派生；动态代码通过注册或进程外 binding，
> 而不是 native class 热注入。**

如果原型能通过第 16、17 节门槛，这条路线既能满足启动后的动态树，也能保住 Contexture 现有的确定性、可解释性和跨语言前景；
如果不能，应在进入大规模实现前被明确否决，而不是依靠后续补丁修复一个错误地基。
