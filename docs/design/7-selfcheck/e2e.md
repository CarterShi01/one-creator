---
doc: design
title: "e2e — 从真实入口验证，且默认不花钱"
status: current
canon_ref: selfcheck
owns: [e2e]
summary: "e2e/ 从真实入口跑五个面，dry 模式全程免费、live 才调计量模型；三重成本门保证 claude -p 只在显式打开时才被调起，且高危动作在结构上够不到——mock 跑在无 remote 的一次性 demo repo 里。"
last_reconciled: "2026-08-17"
---

# e2e

## 它解决什么问题

[`selfcheck.md`](selfcheck.md) 说端到端分三层（功能 · 旅程 · 全景），这一篇讲这一层**怎么跑、
怎么保证默认不花钱、怎么诚实标注自己覆盖不到什么**。一个 harness 如果默认要花钱才能跑，
它就不会被经常跑；如果覆盖范围说不清楚，一次绿色报告会给出假信心。

## 入口与前置条件

`e2e/run.sh`（`dry` · `live` · `list` · `audit` · `record` · `report`）在能连
tailnet 的机器上跑——[Brain MCP](../glossary.md#brain-mcp)（见
[`brain-mcp.md`](../3-control/brain-mcp.md)）鉴权即 tailnet 成员资格，无 token。
`e2e/run.sh audit` 强制用例目录（`e2e/CASES.md`）与实际 `tc_<ID>` 函数对齐，
清单不许和实际测的东西脱节。

## dry 默认免费，live 要显式打开且花钱

`dry` 全程不调计量模型：走真线的 MCP 调用是 Zone-0（免费），`live` 用例直接 skip。
`live` 会真花钱——`claude -p` 按 API 费率计入计量额度池，订阅不覆盖，默认用
sonnet 省钱，真实 journey 每条调用带 `$2.00` 的 provider budget 硬闸。

## 三重成本门

`claude -p` 只在三条同时成立时才会被调起：`OC_E2E_ALLOW_CC=1`、本轮隔离成本门文件存在、
`E2E_MODE=live`。任何一条不满足，`e2e/lib/cc-mock.sh` 直接 `exit 3`，零花费、
根本不调 `claude`。成本门与全部写入 fixture 同属一个临时根，进程退出时 trap 精确删除，
**总会恢复 OFF**。

## 高危动作在结构上够不到，不靠审批门

mock 在**无 remote 的一次性 demo repo**里、以该 repo 为 cwd 运行——push、deploy、
花钱、改凭证不是被规则挡住，是物理上够不到。这条结构性隔离是唯一保护，harness
本身不依赖任何审批门。真做不下去时 mock 发 `signal(blocked, ...)`，不是假装 `done`。

## claude -p mock 覆盖到哪，诚实说明覆盖不到哪

mock 忠实覆盖"手动 CC 的自主执行段"：挑活（`work_next` + `work_context`）、真实读写文件、
跑命令、`work_signal(done|blocked)`——这四步都是真线真调，不是伪造。

它**不覆盖**的是"人"的那一段：逐条 permission 人工审批（现用 `bypassPermissions` 全放行）、
多轮人机对话/中途纠偏、人的品味与战略改向。**做管道回归够用且真实；做手动 CC 的人机
UX 测试它不是替身**——这条边界写清楚，是为了不让一次绿色的 dry 跑被误读成"人机交互也验过了"。

## 跨界旅程：不要把 webui 和 CC 分开测

真人不是在 CLI 里干一段、再单独点 webui，而是在多个面之间穿插操作。单面用例
（`e2e/cases/*.sh` 里的 `PC*`/`KB*`/`TM*`）是功能级覆盖，会保留；但测"一个人的真实操作路径"
需要 `e2e/scenarios/` 里的 journey 用例，三个面共享同一个 kanban board 当真值。

浏览器用例目前是人工操作 + `e2e/run.sh record` 回填——`run.sh`（bash）能起
`claude -p`，但调不了 a-browser（那是只有交互式 agent 能调的 MCP 工具），自动穿插需要
一个同时握着 a-browser 和 shell 的 agent 级 driver，bash 单独做不到。

## 报告：机器收据，不是伪造的成本数字

每次 `dry`/`live` 跑完自动渲染报告，`e2e/report/report-<RUN_ID>.md` 含 pass/fail/skip 总计、
按面汇总、逐用例明细，**有任意 fail 时退出码非零**，可挂 CI。live actor 的每一步旁路写出
`steps/<label>.receipt.json`——provider-aware 的机器收据（usage、cache、turn、latency、
provenance），订阅/未知计费方式只报 usage，不伪造现金成本。

## 自检

```bash
./e2e/run.sh dry              # 全套 auto 用例，免费
./e2e/run.sh audit            # 用例清单与 tc_ 函数对齐检查
./e2e/run.sh live --only <id> # 花钱，务必用 --only 限定范围
```
