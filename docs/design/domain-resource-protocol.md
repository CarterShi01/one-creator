---
doc: design
title: "Domain Resource Protocol — owner 声明、操作与 MCP Resource"
status: current
summary: "十个 Domain Manifest 定义各自 truth、refs、Resources、mutations、ops、manager 与 disclosure；owner provider 直接注册 Resource，Capability Catalog 负责全局发现，Storage Catalog 只负责物理 custody。"
canon: domain-resource-protocol
adrs: ["0115", "0113", "0112", "0110", "0107", "0106", "0105", "0104", "0101", "0034", "0036", "0055", "0069", "0076", "0080", "0081", "0091", "0095", "0097", "0099"]
last_reconciled: "2026-08-15"
---

# Domain Resource Protocol

## 0. 结论

> 业务资源的统一点是自己的 owner Domain；MCP 是访问协议，Storage 是物理 custody，Team 是管理能力，
> 它们都不替代 truth owner。

当前 validator 闭集有十个 manifest：architecture、desk、goal、infra、memory、notebook、project、
project-intent、team、workitem。Context 不在闭集中；宿主 Context Protocol 由 Goal/Project/WorkItem 自己登记。

## 1. Domain Manifest

每份 `<domain>/domain.yaml` 由 `domain/core/domain-manifest.schema.json` 约束，至少表达：

```text
schema_version · domain · title · summary
truth · refs · resources · mutations · ops
manager · commands · disclosure
```

Manifest 只声明 owner surface，不复制 Tool 参数、正文、Storage 路径或 persona 注册集。代码锚点必须存在；
声明的 mutation、Resource template 与 manager 必须可由生成器/validator 追溯。

## 2. Truth Owner

| Resource family | Truth owner | Resource 例 |
|---|---|---|
| Goal/Area/Focus | Goal | `goal://*`、`area://*` |
| Project/Intent/Documents | Project / Project Intent | `project://*`、`project-intent://*`、`repo://*` |
| WorkItem/Work Unit/Artifact | WorkItem | `workitem://*`、`work://*`、`artifact://*` |
| Memory | Memory | `memory://*` |
| Desk | Desk | `desk://*` |
| Notebook | Notebook | `notebook://*` |
| Team/Infra/Architecture | 各声明域 | `team://*`、`infra://*`、`architecture://*` |
| Card/DAG/Run | Execution application boundary | `board://*` 与 execution tools |

Artifact Resource 只返回 metadata 与 refs；正文继续由 `repo://`、`work://` 等 ref owner 提供。

## 3. Resource 与 Tool

- 有稳定地址、可幂等读取的对象用 Resource；
- 搜索、过滤、诊断、mutation 与运行控制用 Tool；
- `resources/list` 与 `resources/templates/list` 由 owner provider 的反射/注册合成；
- 不存在手写全局 Resource aggregator 或 Context 母路由；
- Resource provider 必须执行 owner visibility、byte budget、path traversal 与 error-shaping 规则。

Memory、Desk、Notebook、Project、WorkItem 都直接提供各自 Resource adapter。Brain MCP server 只注册这些
provider，并在 transport boundary 注入认证 principal。

## 4. Mutation Contract

Mutation 不是通用 CRUD。每个 operation 必须声明业务动词、输入 schema、授权、approval、validate-after
与审计语义。

Domain declaration approval 与运行时 Agent approval 分开：前者决定能否改变长期 truth，后者只决定一次
run 是否可继续。Provider 或 Hand 不能因自己支持 approval 就越过 owner mutation。

## 5. Manager 与 Hand 平级

Manager profile 表达“谁具备管理这类资源的能力”，不表达资源住在 Hermes。Claude Code、Codex、Hermes
都通过同一 MCP owner surface 工作；Provider profile 是执行环境，不是 authority。

认证 principal、role、hand 与 project 是四根正交轴。能力登记不能替代行级 owner/visibility 判断。

## 6. Capability Catalog

```text
domain.yaml ×10 + team/core/catalog.yaml + commands
        │ domain/ops/gen-domain-capabilities.py
        ▼
.gen/domain-capabilities.v1.json
        │
        ├─ domains / resources / refs / mutations / managers / commands indexes
        └─ brain-mcp/kernel/disclosure_catalog.py
```

Catalog 是派生名录，有 source hash 并受 `--check`。它负责全局发现和 progressive disclosure，不拥有
正文，也不成为 authorization 白名单。

## 7. Context 的位置

Context 只剩共享 typed protocol 与宿主实现：

```text
domain/context.py
goal/context.py
project/context.py
workitem/context.py
brain-mcp/app/context_compiler.py
```

宿主 `/context` Resource 由其 Manager 反射；Source 正文仍由目标 owner Resource 提供。不存在 Context
manifest、manager、Tool、index 或 carrier catalog。

## 8. Storage 边界

Storage Catalog 统一 address、backend、custody、recovery strategy。`custody.normal_read=false` 的 recovery
store 对 runtime purpose fail closed。Storage 不解释 WorkItem 状态、Memory 内容或 Project visibility。

## 9. 不变量

- 每份正文和结构化事实只有一个 Truth Owner；
- Resource URI parsing 与读取逻辑归 owner；
- mutation 复用 owner contract，不退化为 CRUD；
- Capability Catalog 只派生，不手写第二清单；
- Context 不聚合 owner Resources；
- Provider、Team、Brain、Storage 都不吞并业务 owner；
- unavailable owner 明确失败，denied/absent 不泄露；
- manifest closed set、代码锚点与生成物始终通过 validator。

---

*维护：Domain surface 改变时同时更新 owner manifest、生成物与本章。*
