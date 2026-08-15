---
doc: design
title: "Domain Resource Protocol — DomainSurface v2、Owner 与 MCP Resource"
status: current
summary: "一级公民通过公共 Manager 协议发布 DomainSurface；Brain 与 Agent Profile 分别反射 wire 和 System Profile。"
canon: domain-resource-protocol
adrs: ["0115", "0113", "0112", "0110", "0107", "0106", "0105", "0104"]
last_reconciled: "2026-08-15"
---

# Domain Resource Protocol

## 0. 结论

业务资源的统一点是自己的 Owner Domain。MCP 是访问协议，Storage 是物理 custody，Team 是独立的业务
经验 Domain；三者都不替代 truth owner。当前公共协议是 `DomainSurface v2`，不再是散落的
`domain.yaml` 和全局 capability catalog。

## 1. Manager 公共协议

每个一级公民导出一个薄 Manager。公共基类只要求它能稳定提供：

```text
identity · summary · entities · refs · reads · mutations · operator · validation
```

`domain.manager.DomainManager` 负责归一化，`domain.surface.DomainSurface` 负责不可变值对象，
`domain.surface_compile` 负责发现和反射。已有 Goal、Project、Project Intent、WorkItem、Team、Infra、
Architecture Manager 保持原派生关系；Desk、Memory、Notebook 的小型声明通过同一适配入口进入目录。

```bash
python3 domain/ops/compile-surfaces.py
python3 domain/ops/compile-surfaces.py --check
```

唯一发现产物是 `.gen/domain-surfaces.v2.json`。

## 2. Resource 与 operation

- 有稳定 URI、可幂等读取的对象用 Resource；
- 搜索、过滤、诊断、mutation 与运行控制用 Tool/operation；
- mutation 使用业务动词，不退化成通用 CRUD；
- 每个 provider 执行 owner visibility、byte budget、path traversal 与 error shaping；
- unavailable、denied 与 absent 不互相泄漏。

## 3. 两条平级反射

```text
DomainSurfaceCatalog
  ├─→ Brain SurfaceRegistry / McpClientManifest
  │     tools · resources · templates · schema · approval
  └─→ Agent Profile System Profile
        operator identity · policy · skill · management guidance
```

System Profile 不先生成到 Team，也不由 Team 反射注册 MCP。Brain 和 Agent Profile 各自消费同一份
DomainSurface；Distribution 最后才联合两份 release。

## 4. Truth owner

| Resource family | Owner |
|---|---|
| Goal / Area / Focus | Goal |
| Project / Intent / Documents | Project / Project Intent |
| WorkItem / Work Unit / Artifact | WorkItem |
| Team business experience | Team |
| Memory / Desk / Notebook | 对应 Domain |
| Architecture / Infra declarations | 对应 Domain |
| Card / DAG / Lease / Run | Execution application boundary |

Storage Catalog 只统一 address、backend、custody 与 recovery；它不解释领域状态。Provider Home 也只是运行介质。

## 5. 不变式

- 一个事实只有一个 Truth Owner；
- Manager 只发布语义 surface，不携带 MCP tool name 或 target 安装路径；
- Brain 拥有 wire schema 和运行时授权；
- Agent Profile 拥有 System Profile 正文；
- Team 不充当其他 Domain 的 meta-role 注册表；
- Context 是共享 typed protocol，由 Goal/Project/WorkItem 宿主实现，不成为万能聚合域；
- 生成物都带 source digest 并受 `--check` 漂移门约束。
