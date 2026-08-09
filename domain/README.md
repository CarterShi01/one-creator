# `domain/` — 一级资源管理协议(Domain Manifest)

<!-- design-ref: domain-resource-protocol -->
> 🧭 架构/现状见 [`docs/design/domain-resource-protocol.md`](../docs/design/domain-resource-protocol.md)。
> 本文只答"这个目录里有什么、怎么跑"。

## 它是什么

每个一级公民(`team` `project` `goal` `infra` `context` `workitem` `memory` `execution`)
在自己目录下放一份 `domain.yaml`,回答三个问题:

> 这类资源的**真相在哪**(`truth`)· **能怎么改**(`mutations`/`ops`)· **谁管**(`manager`)

`domain/` 持有的是**协议本身**:那份 schema,以及校验与编译它的工具。
**声明源不在这里** —— 它们散在各域的 `domain.yaml`,由拥有真相的那一侧持有(ADR 0099)。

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
├── core/domain-manifest.schema.json   协议的字段闭集(出生控制:新字段先改它)
└── ops/
    ├── validate_domains.py            校验门:路径存在 · owner 唯一 · URI 能找到 provider ·
    │                                  mutation/manager/command 能追到实现
    └── gen-domain-capabilities.py     编译 → .gen/domain-capabilities.v1.json(全局能力名录)
```

运行期读它的是 `brain-mcp/kernel/disclosure_catalog.py`(渐进披露的名录来源)。
**派生物可 `--check`,手改即漂。**

## 怎么跑

```bash
python3 domain/ops/validate_domains.py             # 校验 8 份 manifest
python3 domain/ops/gen-domain-capabilities.py      # 重新编译能力名录
python3 domain/ops/gen-domain-capabilities.py --check   # 漂移门
```

自测在 `brain-mcp/tests/selftest_domain_manifests.py` 与 `selftest_disclosure_catalog.py`
(它们 `sys.path` 指到 `domain/ops/`,直接调纯函数做红绿例)。

## 加一个新 domain 要做什么

1. 在那个域的目录下写 `domain.yaml`,12 项必填**即使为空也要显式写** ——
   `manager: none` 与"忘了写"必须能区分开。
2. `python3 domain/ops/validate_domains.py` 转绿。
3. 重跑两个编译器并提交派生物。
