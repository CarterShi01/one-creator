# `domain/` — 一级公民对象、操作与 Surface 协议

<!-- design-ref: domain-resource-protocol -->
> 🧭 架构/现状见 [`docs/design/domain-resource-protocol.md`](../docs/design/domain-resource-protocol.md)。
> 本文只答"这个目录里有什么、怎么跑"。

## 它是什么

每个一级公民在自己目录下保留生成的 `domain.yaml`，回答三个问题：

> 这类资源的**真相在哪**(`truth`)· **能怎么改**(`mutations`/`ops`)· **谁管**(`manager`)

`domain/` 持有的是**协议本身**：`Citizen / Manager / OperationSpec`、schema，
以及校验与编译工具。
**声明源不在这里** —— 它们散在各域的 `domain.yaml`,由拥有真相的那一侧持有(ADR 0099)。

Agent 接口编译迁移期间同时保留两份派生物：

- v1 `domain.yaml` 与 `.gen/domain-capabilities.v1.json`：现有消费者继续使用；
- v2 `.gen/domain-surfaces.v2.json`：只含目标无关的对象、操作、资源与 OperatorSpec，供
  Brain MCP 和 Agent Profile 平级消费。

v2 是 additive shadow，不改变 concrete Manager 的继承、`invoke()` 或现有 import path。

## 为什么它不在 `context/`(2026-08-08 搬出)

这三个文件此前住 `context/context-ops/`,占了 `context/` 的 22%(978 行)。
落在那里的原因是历史的:`domain-manifest.schema.json` 恰好曾放在 `context/core/`,
写校验器时就近放了。

但**这两件事正交**:

| | 单位 | 回答 |
|---|---|---|
| `domain` | 一级公民(8 个) | 这类资源的真相在哪、能怎么改、谁管 |
| `context` | 其中**一个**一级公民 | 工作过程中产生的东西怎么积累、精简、上浮 |

证据:8 个 domain 里只有 4 个有 `carriers[]`(context 相关的声明),另 4 个
(`goal`/`infra`/`project`/`team`)一条都没有 —— 一个与 context 强相关的容器不会有一半是空的。
而 `carriers` 在 manifest schema 里本来就是**选填**。

按"改一件事动一个目录":改 Domain Manifest 协议不该动 `context/`。

## 目录

```
domain/
├── refs.py / definition.py / surface.py / provider.py
│                                      v2 稳定引用与 typed Surface 协议
├── surface_compile/                   v2 确定性编译器
├── core/domain-manifest.schema.json   v1 兼容协议
├── core/domain-surface.schema.json    v2 Catalog 协议
└── ops/
    ├── validate_domains.py            校验门:路径存在 · owner 唯一 · URI 能找到 provider ·
    │                                  mutation/manager/command 能追到实现
    ├── gen-domain-capabilities.py     编译 → .gen/domain-capabilities.v1.json
    └── compile-surfaces.py            编译 → .gen/domain-surfaces.v2.json
```

运行期读它的是 `brain-mcp/kernel/disclosure_catalog.py`(渐进披露的名录来源)。
**派生物可 `--check`,手改即漂。**

## 怎么跑

```bash
python3 domain/ops/validate_domains.py             # 校验 8 份 manifest
python3 domain/ops/gen-domain-capabilities.py      # 重新编译能力名录
python3 domain/ops/gen-domain-capabilities.py --check   # 漂移门
python3 domain/ops/compile-surfaces.py             # 生成 v2 shadow catalog
python3 domain/ops/compile-surfaces.py --check     # v2 漂移门
python3 domain/tests/selftest_surface_v2.py        # stable ref/parity/boundary 红绿例
```

自测在 `brain-mcp/tests/selftest_domain_manifests.py` 与 `selftest_disclosure_catalog.py`
(它们 `sys.path` 指到 `domain/ops/`,直接调纯函数做红绿例)。

## 加一个新 domain 要做什么

1. 用 concrete Manager/Model 或显式 provider 声明该域，并生成 `domain.yaml`；迁移期手写域仍须
   维持 12 项必填，`manager: none` 与“忘了写”必须能区分开。
2. `python3 domain/ops/validate_domains.py` 转绿。
3. 重跑 v1/v2 两个全局编译器并提交派生物。
