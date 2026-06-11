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

## 评估方法:真 LLM 路由 + 行业基准 + 规模标注集(2026-06-11 新增)

keyword 基线只测"routing.md 关键词覆盖",**测不出真实路由效果**(用真 LLM 才行)。新方法 = **四层评估 SOP**,
每层回答一个不同的问题、用不同手段,诊断时按层定位:

| 层 | 回答的问题 | 手段 | 工件 |
|---|---|---|---|
| ① **机制层** | 我们的 LLM 路由【引擎】可靠吗(对标 SOTA)? | 接行业标准库:CLINC150(英)、MASSIVE zh-CN(中) | `bench/clinc_bench.py`、`bench/massive_bench.py` |
| ② **真路由层** | 在【我们的角色】上路由对不对? | `OC_ROUTER_MODE=llm` 喂真 roster owns/does_not + 注入 MEMORY,跑标注集 | `router_provider.py` + `run_local.py` |
| ③ **规模层** | 全角色 + 真实口水话下的混淆在哪? | LLM 生成大规模标注集(每角色 N 题),算 per-role 混淆矩阵 | `gen_team_probe.py` → `probe-200.csv` |
| ④ **入口层** | 专业角色守得住车道吗(does_not)? | `OC_ROUTER_MODE=role`+`OC_ROLE`,验 accept/escalate | `router_provider.py` |

**诊断分层(关键):** 准确率低时——① 基准低 = 引擎/模型问题;② llm 模式对而 keyword 错 = 关键词覆盖问题;
③ 混淆矩阵里某角色 recall 低且被固定误判成另一角色 = **团队 owns 重叠(团队设计债,非路由器,加提示无效)**。

**真路由器三档保真度**:`keyword`(0 成本代理)→ `llm`(真语义,经 `cli-proxy-api` 127.0.0.1:8317 调 brain-model,
计量/LKEAP 合法通道**非 OAuth**)→ `kanban`(生产 cto + MEMORY,最保真,需容器)。`OC_ROUTER_CONTEXT` = MEMORY 注入代理。

以下是用这套方法跑出来的结论 ——

### 路由器三档细节(`router_provider.py` 的 `OC_ROUTER_MODE`)
- `keyword`(基线代理,0 成本)→ `llm`(★真语义路由:喂 roster 的 owns/does_not 给 brain 模型,经
  `cli-proxy-api` 127.0.0.1:8317)→ `kanban`(生产 cto + MEMORY,最保真,需容器)。
- `role`(+`OC_ROLE=<role>`):**入口帽子测试**——以某专业角色身份进来,验证它该接的 accept、不该接的
  escalate(does_not 执行)。实测专业角色**守得住车道**(自己的 accept、别的一律 escalate 给 cto)。
- `OC_ROUTER_CONTEXT`=MEMORY.md 注入代理(产品背景)。实测注入"产品=蒙文 App"后,"蒙文显示怪"从
  pm 救回 mongolist——**证明 MEMORY 注入是关键,不是可选**(下一档 `kanban` 的价值)。

### 行业基准(`bench/`,验证路由【机制】对标 SOTA;标签≠我们角色)
- `clinc_bench.py`(CLINC150,英,150 路+OOS):**in-scope 92% · OOS 召回 56%**(SOTA ~95% / 40-88%)。
- `massive_bench.py`(MASSIVE zh-CN,**中**,60 路,HF datasets-server 直取):**86%,正踩微调 SOTA(~85-88%)**。
- → **路由机制中英文都到 SOTA;唯一弱点 = OOS/escalation**。

### 优化结论(关键:别盲追基准指标,按我们的分布优化)
- strict prompt 在 CLINC 把 OOS 56%→70%(in-scope 仅 -0.7%);但移植到我们路由器后**过度升级**——
  我们真实输入**真-OOS 率低**(绝大多数请求都属于某角色),激进升级砸掉清晰任务。
- **定版 = commit-leaning(清晰就判角色)+ 多步/战略→cto + 易混淆区分 + 无法解析兜底 cto**。
- 规模化:`gen_team_probe.py` 用 brain 模型生成 176 道口水话(8/角色×22),`probe-200.csv`。最终路由器
  **~75%**;**frontend/qa/devops/finance/support/code-reviewer/market-researcher 等 owns 清晰的角色 8/8**;
  **gtm 集群(marketing-lead/seo/social-media/growth)+ researcher↔market-researcher 边界糊 = 团队 owns 待收紧**
  (加路由提示无效:75.6%→75.0%,证明是团队设计债,不是路由器)。

### 怎么跑
```bash
cd team/eval
OC_ROUTER_MODE=llm OC_ROUTER_CONTEXT="产品=蒙文App" python3 run_local.py probe-team.csv out.json  # 真路由
OC_ROUTER_MODE=role OC_ROLE=security python3 router_provider.py "钱还够烧几个月"                    # 车道测试
python3 bench/clinc_bench.py      # 英文机制基准 vs SOTA
python3 bench/massive_bench.py    # 中文机制基准 vs SOTA
python3 gen_team_probe.py         # 重新生成大规模口水话集
```
⚠️ temp=0 仍有 ±2-3 分 run-to-run 噪声(小集),大集(176)更稳。模型经计量 Anthropic/LKEAP 合法通道,非 OAuth。
