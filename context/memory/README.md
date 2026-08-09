# `context/memory/` — 中心化记忆(component)

**这个目录只有协议,没有实现 —— 这是刻意的。**

它登记的 5 条 carrier(`global-memory` · `user-profile` · `global-notes` · `runlog` ·
`project-memory`)声明在 `memory/domain.yaml`,truth 归 `memory` 域与 `federated`,
**不归 context**。

运行期实现在 [`brain-mcp/domains/memory/`](../../brain-mcp/domains/memory/)(1339 行):
布局 `memory_space.py` · 业务与归属闸 `memory_center.py` · 引擎 `bm_engine.py`。

## 为什么不搬进来(ADR 0101 明确不做)

`context/` 按 [`declaration-modules.md`](../../docs/design/declaration-modules.md) 的铁律是
**声明期**;那 1339 行是**运行期**(归属闸、引擎 port、MCP 工具面)。
铁律原话:「运行时→brain-mcp」。搬进来会让 `context/` 第一次持有运行期代码,
破坏它与 `team`/`goal`/`infra` 的同构。

**空目录是诚实的**:它说明这一类 context 存在、且它的工具不在这里。

设计见 [`docs/design/memory-plane.md`](../../docs/design/memory-plane.md)。
