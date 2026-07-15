# Mode B 无人值守自动化(run-all)

把散落的十个 `sN/journey.sh` 串成**一条命令、真实环境、无人值守**跑完并出终局矩阵。
不 mock:actor 是真 `claude -p`,断言走真 MCP,judge 走真 LLM。

```bash
e2e/scenarios/run-all.sh --list          # 探活 + 依赖计划(零花费,先看这个)
e2e/scenarios/run-all.sh                  # 跑所有依赖满足的场景 → 独立 judge → 汇总
e2e/scenarios/run-all.sh --only s1,s4     # 只跑指定
e2e/scenarios/run-all.sh --skip s6        # 跳过(如不想停脑)
e2e/scenarios/run-all.sh --no-judge       # 不调 LLM 判分(省钱,仍出硬断言矩阵)
e2e/scenarios/run-all.sh --l2-local       # 无远程 L2 手时,s0 走本机安装
```

## 四块机制(全在 `e2e/scenarios/`,绝不碰主代码)

| 件 | 职责 |
|---|---|
| `run-all.sh` | 编排器:探活 → 依赖门控(缺手的场景 skip 不 fail)→ **串行**跑(F9 教训:并行会互删成本门)→ 每场景判分 → 汇总。s6 停脑强制末位 + 跑完兜底拉回脑。 |
| `lib/preflight.sh` | 真实探活:座舱 :8932 / thin :8930 / L2 ssh / judge 后端,导出 `CAP_*`。探不到 = 依赖它的场景 skip。 |
| `lib/judge.py` | 独立软判:后端 = 8317 上**跨-provider** 模型(默认 `tc-code`/腾讯 HY),与被测 `claude -p`(Anthropic 订阅)不同厂不同通道 → 规避"运动员兼裁判"。盲判,只读 transcript + 硬断言,补"好不好用/符不符合预期"。 |
| `lib/aggregate.py` | 扫批次目录出 `SUMMARY.md` 终局矩阵(替代手写 FINDINGS 矩阵);有硬 fail → exit 1(可当 CI 门)。 |

## 产物

批次目录 `report/mode-b/all-<ts>/`,每场景一个子目录(`results.jsonl` 硬断言 + `steps/*.md`
condensed transcript + `judge.json` 软判 + `meta.json` ran/skip)+ 顶层 `SUMMARY.md`。

## 什么自动化了、什么没有(诚实边界)

**已自动化(放开权限/工程即可):** 流程审批门(actor bypassPermissions + 三重成本门自动开合)·
拉起真环境探活 · 断言执行 · 独立判分执行 · 汇总。**九成步骤无人值守。**

**结构性人门(放开权限也去不掉,记为 skip):**
- **硬门有效性** —— 测的就是"能不能拦住未授权动作";被测系统自己有权过 = 等于没测。
- **系统外 ground truth** —— 如"创始人手机收没收到飞书审批"(S8),真相不在任何可读日志里。
- **判分独立性 + 新手视角** —— judge 必须独立于被测者(已用跨-provider 模型缓解);"第一次用"的
  可发现性取样,内部人视角有污染。

> 硬断言 = Zone-0 客观权威;judge 分 = 独立软信号(参考)。二者分层,不互相顶替。
