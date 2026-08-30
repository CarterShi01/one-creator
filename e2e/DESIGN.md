# E2E harness 设计

## 验证对象

E2E 只把 OC App 视为单一公开 facade：客户端先调用四个 Contexture 网关动词，再用斜杠
`ref` 调用业务能力。不同 principal 使用同一 `:8932/mcp` 端点，权限差异来自身份与 Project scope，
不是独立服务或端口。

```text
cases / journeys / Cockpit
            │
            ▼
   Contexture MCP facade :8932
            │
            ▼
  OC App application modules → authorities / external adapters
```

完整系统边界见 [`docs/design/00-system/system.md`](../docs/design/00-system/system.md)，接口契约见
[`docs/design/30-interfaces/interfaces.md`](../docs/design/30-interfaces/interfaces.md)。

## 分层

| 层 | 位置 | 用途 |
|---|---|---|
| 功能断言 | `cases/*.sh` | 快速验证单个公开能力与退役不变量 |
| 当前旅程 | `journeys/*.sh` | 跨能力写闭环、项目边界、命令覆盖 |
| 黄金旅程 | `golden/` | 三种真实使用方式的发布级终态、隔离、清理与回执 |
| 能力探针 | `capability/` | 由能力声明派生覆盖面和边界检查 |
| 共享隔离件 | `journeys/lib/` | 为 M 轴旅程提供 actor、浏览器与临时工作区 |

`run.sh` 是唯一受支持的入口。旧 `scenarios/s*`、`scenarios/p*` runner 已退役，不能承载新的架构契约。

## 不变量

1. ACT 与 ASSERT 都走公开 MCP wire，不直接导入 `oc_app` 内部实现。
2. 默认 `dry` 不调用计量模型；真实模型只由显式 `live`/`llm` 模式开启。
3. 模型 actor 的 cwd 必须是无 remote 的临时 clone，HOME 与成本门也必须位于隔离根。
4. 用例目录与实现必须通过 `run.sh audit` 双向一致。
5. 运行报告只用于诊断；稳定结论进入自动化闸、ADR 或当前设计文档。
6. `golden --mode full` 不接受缺凭据、缺容器或缺外部事件证据的 skip；每条旅程必须留下
   业务终态和 cleanup 证据，而不只断言进程退出码。

## 三条发布级黄金旅程

| ID | 使用方式 | full 模式的业务终态 |
|---|---|---|
| GJ01 | Interactive Hand | Claude Code 与 Codex 均通过认证 facade 工作，并只在无 remote 的隔离仓库写入精确标记 |
| GJ02 | Task Automation | Kanboard Task、Prefect flow 和 Omnigent Session 引用闭合；真实模型输出、token 与费用可核验 |
| GJ03 | Resident Hermes | Schedule、Cockpit Action Chat 与飞书外部事件入口均可唤醒/证明常驻服务，模型输出持久可追踪 |

三条旅程共用 registry、临时根、敏感信息脱敏和原子 JSON 回执。`contract` 模式用于零模型费用的
快速回归；`full` 模式用于架构发布。详细断言见 [`golden/README.md`](golden/README.md)。

## 扩展规则

新增确定性检查时，在 `cases/*.sh` 注册 `CASE` 和对应 `tc_<ID>`，并同步 `CASES.md`；新增跨能力
流程时放入 `journeys/` 并在 `run.sh` 注册。任何新增模型调用都必须复用已有隔离 fixture，且不得
默认启用。完成后至少运行：

```bash
bash e2e/run.sh audit
bash e2e/run.sh dry --only <ID>
bash e2e/run.sh golden --mode contract
```
