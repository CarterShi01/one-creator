# team/eval — 评估体系(promptfoo + 薄胶水,glue-only)

> 实现自《team 评估体系:深度调研 + 批判式落地方案》(`docs/team-eval-system-research.md`)。
> 设计取向:**复用开源(promptfoo)+ 几十行胶水**,绝不引入常驻可观测平台;
> 评估总投入硬上限「开发 <5%、每次系统升级人工 <30 分钟」。
>
> ✅ **一键验证(改完任何东西先跑这个):**
> ```bash
> cd team/eval && python3 selfcheck.py        # 28 项离线确定性校验,全绿才算完备
> ```

## 它测什么(对应报告三诉求)

| 诉求 | 这里怎么测 | 文件 |
|---|---|---|
| ① 分层切分合理性 | 混淆矩阵**非对角线** + 稀有角色召回 + 软失败标注 | `summarize.py` → `eval-summary.json` |
| ② 成本最优 | (阶段1)kanban result 旁路 wall_clock/hitl/retry 字段;不画 Pareto | dispatcher 落字段(`vendor/.../kanban_db.py`) |
| ③ 动态高效性 | 冻结**锚点**集 + 事件触发回归差分 + **记忆消融** | `anchor/`、`anchor-diff.sh`、`memory-ablation.sh` |

## 文件地图

```
team/eval/
├── promptfooconfig.yaml         # golden 路由命中率(promptfoo 规范运行器)
├── golden.csv                   # 你维护的标注集 task→expected_role(资产)
├── router_provider.py           # 被测路由器。两模式:keyword(基线)|kanban(真 router,§6.0)
├── summarize.py                 # promptfoo 结果 → eval-summary.json(+混淆/稀有/软失败)
│                                #   并追加 eval-history.jsonl(记忆哈希+模型+git版本,可比底座)
├── run_local.py                 # 离线 promptfoo 等价运行器(无 node/网络也能跑 & CI)
├── eval-summary.json            # 最新快照(webui Team→Calibrate 读它);sample=true 即基线
├── selfcheck.py                 # ★校验门:28 项离线确定性测试
├── anchor/
│   ├── anchor.csv               # 冻结锚点探针(绝缘标准考卷,DO-NOT-MEMORIZE)
│   └── README.md
├── promptfooconfig.anchor.yaml  # 锚点集独立 config(promptfoo 的 tests 写死,必须分文件)
├── leak-check.sh                # 反查 grep:锚点题面若进 MEMORY/runlogs 即报 LEAK
├── anchor-diff.sh               # 事件触发的锚点回归差分(告警非阻断)
├── memory-ablation.sh           # 记忆 ON/OFF 客观差分:记忆是资产还是污染
├── install-hooks.sh + hooks/    # 把 anchor-diff 装成 MEMORY.md 的 post-commit 钩子
└── validators/                  # 执行式真值(不用 LLM 裁判)
    ├── dev.sh / qa.sh / security.sh / mongolist.py   # 各带 --selftest
    └── fixtures/                 # mongolist 真值对照表(占位,mongolist 替换为真案例)
```

## 怎么跑

**① 路由命中率(规范路径,promptfoo):**
```bash
npx promptfoo@latest eval -c promptfooconfig.yaml -o results.json
python3 summarize.py results.json eval-summary.json     # 写快照 + 追加 history
```
没有 node/网络时用离线等价:`python3 run_local.py golden.csv results.json && python3 summarize.py results.json eval-summary.json`

**② 切真 router(阶段0 最高优先前置,§6.0):**
```bash
export OC_ROUTER_MODE=kanban
export OC_ROUTER_CMD='python3 -m hermes_cli.kanban_decompose --assign-only --task {task}'  # 真路径
# 之后再跑 ①;eval-summary 的 sample 改 false。未知/被丢弃 assignee → __dropped__ sentinel
```

**③ 动态:事件触发(改 MEMORY/换模型后),装一次钩子即自动:**
```bash
./install-hooks.sh           # 装进 MEMORY.md 所在 repo 的 post-commit
./anchor-diff.sh             # 也可手动跑(换模型时)
./memory-ablation.sh         # 记忆 ON/OFF 客观差分
./leak-check.sh              # 锚点绝缘体检
```

## 设计纪律(吸收红队,见报告 §8)

- **断言保持 `type: equals`**(确定性,零 judge);近义误判靠 `soft_fail` 标注 + 人眼决定是否扩 `routing.md`,**不改成 rubric**(避免引入 judge 偏差)。
- **混淆矩阵是调试镜,不是 KPI**——不对非对角线做梯度优化(防 Goodhart)。
- **不上**:常驻 Langfuse/Opik/Phoenix、PSI/KL 连续漂移监控、月度 κ 校准、23×23 代价矩阵、pass^k 重跑。理由见报告 §8。
- **cadence 按事件不按时间**:改路由/prompt、大改记忆、换模型 三类事件后才跑锚点差分。
- **写操作不派给 cto**(`hand:none`/dispatcher-only);改 summarize/加字段是 dev/qa/architect 的活。

## 现状 / 待运行时接通

- ✅ 阶段0:混淆矩阵、稀有召回、软失败、版本三元组 history、真 router 接缝 —— **已实现,selfcheck 全绿**。
- ⏳ 需活体运行时:`OC_ROUTER_MODE=kanban` 接真 cto router;dispatcher `result` 落成本字段;`gh pr checks` 接真 PR。接缝已就位,接上即生效。
- ⏳ mongolist 真值表为占位,需 mongolist 角色一次性填真实 FVS/MVS 案例(`validators/fixtures/`)。
