---
doc: design
title: "e2e — 分层发布闸与真实入口旅程"
status: current
canon_ref: selfcheck
owns: [e2e]
summary: "agent_interface_gate 定义 offline、install、live、hand、release 五档机器收据，e2e harness 补 Hand 与 Runner 旅程；当前 offline 组合闸停在目录校验断点，模型调用仍只在显式计量档开启。"
last_reconciled: "2026-08-25"
---

# e2e

术语：[Capability](../glossary.md#capability) · [Distribution](../glossary.md#distribution) ·
[Hand](../glossary.md#hand) · [Host](../glossary.md#host) · [OC App MCP](../glossary.md#oc-app-mcp) ·
[Runner](../glossary.md#runner) · [principal](../glossary.md#principal) ·
[Application](../glossary.md#application) · [Cockpit](../glossary.md#cockpit) ·
[Module](../glossary.md#module) · [Module API](../glossary.md#module-api) ·
[operator](../glossary.md#operator) · [Storage](../glossary.md#storage) ·
[Team](../glossary.md#team) · [WorkItem](../glossary.md#workitem)

## 发布闸是主入口

`tools/verification/agent_interface_gate.py:15` 是 Agent interface 的分层编排器。每一档包含前一档，
首个失败立即停止，并把命令、状态、时长和日志写到 `.oc/verification/<stamp>-<mode>/receipt.json`。

| 模式 | 增量证明 | 外部条件 |
|---|---|---|
| `offline` | 分层、Contexture、Module 合同、Host、生成物、Distribution、Runner、external | 不启动线上服务，不调模型 |
| `install` | 三种 Hand 的 native install/leave | 目标 CLI/validator 可用 |
| `live` | 已部署 MCP 四个 gateway tools、三个 Distribution bundle、Runner bundle 与 launcher | `OC_APP_BASE_URL`，鉴权时用 `OC_TOKEN` |
| `hand` | `e2e/run.sh live` 的交互式 Hand smoke | 明确允许计量模型与测试 endpoint |
| `release` | e2e dry 全集与 Runner zone0 | release 环境完整 |

`tools/verification/check_live_agent_interface.py:30` 使用正式 MCP client，验证 MCP 只暴露
`contexture_discover/open/invoke/invoke_read_only` 四个协议工具，并逐字节核对远端 bundle 与本地生成物。
组合器的 `offline` 当前在 `check_domain_layout.py` 停止，具体断点和可独立通过的证据见
[`selfcheck.md`](selfcheck.md)；模式表描述编排顺序，不代表当前已有全绿 release receipt。

## Hand case harness

`e2e/run.sh:1` 提供 case、capability/boundary probe、隔离 master 与 Runner 入口：

- `dry` 跑静态、文件系统与 deterministic case，跳过 model/browser；
- `live` 开启 Claude CLI mock，模拟 Hand 自主执行段；
- `llm` 只跑显式 true-model journey；
- `audit` 对齐 `e2e/CASES.md` 与已注册 case，并执行工作区安全闸；
- `capability` 遍历 live Contexture gateway 并与 wire baseline 比较，`boundary` 验证 auth、读写、namespace
  与 principal scope 负例；
- `master-up/master-down` 用隔离 Storage 启停当前 checkout 的 OC App、Prefect 与 Kanboard；
- browser case 由 operator 驱动后用 `record` 回填机器结果。

`e2e/lib/mcp_call.py:12` 把业务 ref 翻译成四个 Contexture gateway tool 的调用，并在每个 Streamable
HTTP 请求发送 `Authorization: Bearer $OC_APP_TOKEN`。`run.sh` 优先使用显式 `OC_APP_TOKEN`/
`OC_E2E_TOKEN`，也可从 `.env` 解析 founder token；scope probe 另使用可选的 runner principal token。
缺 token 时 wire 请求按 OC App 的 fail-closed 规则返回 401。

## 成本与工作区隔离

`claude -p` 只有在 `OC_E2E_ALLOW_CC=1`、本轮临时 headless gate 存在、`E2E_MODE=live` 三项同时成立
时才能启动。`e2e/run.sh:51` 用 `mktemp` 创建无 remote 的 demo repo 沙箱，退出时只清理该已验证前缀；
模型拿不到真实仓 remote，也不能靠 prompt 规则越过这条物理边界。

每次 case run 生成 JSONL 与 Markdown 汇总；任意 fail 令进程非零。模型步骤另写 provider-aware receipt，
未知计费方式只记录 usage，不推测现金成本。

## Runner 轴

`e2e/runner/run.sh:1` 把自动执行验收分为：

- `zone0`：幂等 producer、mode/capacity、lease fencing、HITL resume、restart recovery、kick fallback、
  project isolation、driver degrade、canary、cron、role fallback 与 card tool policy；
- `online`：真实 Hand driver 的长跑与并发；
- `full`：zone0 + online，默认把 skip 视为未完成验收；
- `endurance`：超过生产 TTL 的 lease renewal。

结果写 `e2e/report/runner-axis/<run>/summary.{json,md}`。在线与 endurance 档可能消耗模型或真实执行资源，
不属于默认 offline 闸。

## 常用入口

```bash
uv run python tools/verification/agent_interface_gate.py offline
uv run python tools/verification/agent_interface_gate.py live
bash e2e/run.sh audit
bash e2e/run.sh capability
bash e2e/run.sh boundary
bash e2e/run.sh runner zone0
```

实现锚点：`tools/verification/agent_interface_gate.py:15`、
`tools/verification/check_live_agent_interface.py:30`、`e2e/run.sh:1`、
`e2e/lib/mcp_call.py:18`、`e2e/runner/run.sh:1`。
