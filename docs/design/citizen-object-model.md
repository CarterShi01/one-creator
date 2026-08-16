---
doc: design
title: "一级公民对象模型 — Model、Manager、DomainSurface 与双投影"
status: current
summary: "一级公民以 typed model/definition 表达事实，以 Manager 表达操作，经 DomainSurface v2 同时投影到 Brain wire 与 Agent System Profile。"
canon: citizen-object-model
adrs: ["0115", "0108", "0107", "0106", "0105", "0104", "0103", "0102"]
last_reconciled: "2026-08-15"
---

# 一级公民对象模型

## 0. 一句话

一个一级公民由 owner 的事实模型、`DomainDefinition` 和 Manager 操作面定义；`DomainSurface v2` 是它与
上层系统唯一统一接触协议。Context 是可选宿主协议，不是独立万能公民。

## 1. 典型骨架

```text
<domain>/
├── model.py          typed fact / document / invariant（需要时）
├── manager.py        Manager + operation decorators
├── context.py        optional ContextProtocol
├── core/             owner 的人手写真相或严格 schema（需要时）
├── <domain>-ops/     owner validator / governance（需要时）
└── materialize/      仅该 Domain 自己的业务派生（需要时）
```

目录不要求机械对称。公共要求是 Manager/Definition 能发布完整 surface；没有 as-code 文件、materialize
或独立 operator 的 Domain 不需要为了“长得一样”补空目录。

Desk、Memory、Notebook 仍由 v1 小声明适配进同一 v2 catalog；它们不产生第二套公共协议。

## 2. Model 与 Definition

`Citizen` / `Document` 描述字段、identity、store port 与 invariant。`DomainDefinition` 只补充无法从类型
可靠推导的 target-neutral metadata：

```text
domain ref · title · summary · TruthSpec · optional OperatorSpec
```

它不携带 MCP tool 名、persona 白名单、command、Hand 或安装目录。

## 3. Manager

Manager 的 operation kind 是受控闭集：

| kind | 语义 |
|---|---|
| `read` | 稳定 URI Resource 或 query operation |
| `write` | typed upsert/create，带 precondition、approval、validators |
| `transition` | 显式状态机迁移 |
| `append` / `amend` / `document` | 受限 ledger/document mutation |
| `compile` | 组装判断材料，不让服务端替 Hand 的 LLM 下结论 |

所有 runtime adapter 必须走 `Manager.invoke()`，不能直接调用方法体。Manager 表达领域语义；principal 注入、
authorization、audit 和 transport 属于 Brain。

## 4. DomainSurface v2

```text
DomainSurface
├── DomainDefinition / TruthSpec
├── ObjectSurface(schema + digest)
├── OperationSurface(input/result schema + effects/risk/approval)
├── ResourceSurface(uri template + media/visibility)
├── optional OperatorSpec
└── source_digest
```

所有一级公民汇入 `.gen/domain-surfaces.v2.json`。Catalog 带 schema compatibility、source revision、
content digest，任何字段或实现锚变化都必须经过 `--check`。

## 5. 双投影

```text
DomainSurfaceCatalog
  ├─→ Brain SurfaceRegistry / McpClientManifest
  └─→ Agent Profile System Profile
```

前者是 Tool/Resource 的真实 wire，后者是 operator 的认知与治理说明。System Profile 不先经过 Team；
Team 的 Business Role 另走 Team public API → Business Profile。

## 6. 不变式与验证

- 业务事实只属于 owner；
- concrete Domain 不导入 Brain、Agent Profile 或 Distribution；
- Manager/Definition 不知道 target Runtime；
- Context protocol 不聚合或复制 owner Resource；
- denied 与 absent 对未授权方同形；
- 生成物可从源确定性重建。

```bash
python3 domain/ops/selftest_domain_kernel.py
python3 domain/ops/selftest_context_protocol.py
python3 domain/tests/selftest_surface_v2.py
python3 domain/compiler/build_surfaces.py --check
```
