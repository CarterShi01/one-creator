# team/eval — 原生评测(ADR 0016:复用原生 `kanban_decompose` 路由 + `batch_runner` 引擎)

> **ADR 0016 后这里彻底转向原生**:不再有自造路由器(`router_provider`)、不再有自造离线 harness
> (`run_local` / promptfoo / anchor 漂移子系统)。角色 = 原生 Hermes profile,路由 = 原生
> `kanban_decompose`,执行引擎 = 原生 `batch_runner`。评测引擎、路由器都不自造,这里只放探针资产 +
> 薄 adapter + 回归门。
>
> ✅ **一键回归门(改完任何东西先跑):**
> ```bash
> cd team/eval && python3 gate.py        # 跑原生路由评测,准确率 >= floor(默认 75%)才绿
> ```

## 两个评测:测的不是一回事(别混)

这里有**两层**评测,回答两个不同问题、重量差一个数量级。**不冗余、不互相替代**:

| | 回答的问题 | 怎么测 | 重量 | 用在哪 |
|---|---|---|---|---|
| **`score_native`**(路由打分器) | **活有没有派到对的人?**(任务→角色 分类准确率 + per-role recall + 混淆矩阵) | 按角色描述做路由匹配,一条任务一次 LLM 调用,**不起 worker、不建卡、不执行**(保真档 `decompose` 直接 import 原生 prompt) | 轻:只要 proxy,哪都能跑 | **`gate.py` 日常回归门**(改 roster/描述立刻知道掉没掉)+ **团队设计诊断**(混淆矩阵=哪对角色 owns 重叠) |
| **`batch_runner`**(原生引擎)+ `to_batch` | **agent 把活干得多好?**(端到端执行、trajectory、工具统计) | 把探针转 jsonl,**进程内 Hermes agent 跑完任务**,评轨迹/产出 | 重:要容器、真跑 | 进程内执行质量(⚠️ 见下"批量端到端的硬约束";适配器在,**从未真跑过**,不进 gate) |

**为什么不能拿 batch_runner 顶替 score_native**:原生 `kanban_decompose` **不是干净的"1任务→1角色"分类器**
——它吃已存在的卡 id、还会 fanout 成多卡。所以你没法直接拿它做便宜的"路由准不准"分类打分,**这正是
`score_native` 存在的理由**:它是那个轻量、哪都能跑、能当回归门 + 出混淆矩阵的路由体检仪。

> ⚠️ **批量端到端评测的硬约束(OC 特有)**:`batch_runner` 跑的是**进程内 Hermes agent**(`from run_agent
> import AIAgent`),**不走 kanban dispatch / bridge handoff**。所以对 `external_bridge` 角色(hand≠none,生产里
> 是**人驱动 CC** 执行),它测的是【进程内 Hermes】这个**错的执行器**,不反映真实执行路径。更根本的:
> **"人在环里的外部 CC"与"无人值守的端到端批量评测"本质冲突** —— 执行层一旦有人,就没法无人跑 N 条任务自动给
> 交付物打分。**故 OC 能自动评测的 = 执行之前的一切(路由/分解/机制);不能自动端到端评的 = 人驱动 CC 执行。**
> 这就是 gate 用 `score_native`(路由层)而非 `batch_runner`(执行层)的根因。`batch_runner` 仅对进程内角色有意义。

> 谁的数字是 "~80%":就是 `score_native`(下文"它测什么")。`gate.py` 跑的也是它。**所有已见分数都来自
> `score_native` + `bench`(纯路由/分类调用,不执行任务);`batch_runner` 从未真跑过。**

## score_native 测什么 + 三档(分类 vs 分解,各回答一个问题)

原生 `kanban_decompose` 读 `profile.yaml.description` 路由(`hermes_cli/kanban_decompose.py:87`)。
描述由 `team/scripts/gen-profiles.py` 从 roster 的 `does/owns/does_not` 生成。这里测的就是
**"原生路由 + 我们的角色描述",在我们标注的真实任务上对不对**。

⚠️ **关键事实:原生 `kanban_decompose` 是【分解器】不是【分类器】** —— 它把"做个前端"自动拆成
`研究→设计→实现`,根任务落在**规划角色**,而我们的探针标签是 `1任务→1执行者`。这俩不能直接套,
所以 `score_native` 给**三档**:

| 档(`OC_SCORE_MODE`) | 回答的问题 | 抽取/打分 | 数 | 用途 |
|---|---|---|---|---|
| **`classify`(默认,★gate)** | 这条任务**该由哪一个角色 OWN**? | 描述匹配探针,选**单个**最该 own 的角色 | **~80%** | `gate.py` 回归门 + **混淆矩阵**(团队设计诊断);快(~12 tok/probe) |
| **`decompose`(★保真,#3)** | 原生分解**有没有把活派给对的专家**? | **import 原生 `_SYSTEM_PROMPT`/`_USER_TEMPLATE`** 喂我们的描述,按 **UNION** 算(期望角色出现在分解的任意子任务即命中) | **~78%**(probe-200 全量;某些干净角色子集可达 92%) | 生产路由保真度核对;慢(整段 JSON/probe) |
| **`native`** | (最重)真跑 `hermes kanban decompose` | subprocess + 卡 id,fanout | — | 端到端最保真 |

**为什么 gate 用 classify 不用 decompose**:① classify 给**混淆矩阵**(谁误判成谁=owns 重叠=团队设计债),
decompose 的 UNION 召回 92% 会把混淆矩阵打稀、丢掉这层诊断;② classify 对描述退化**更敏感**(回归门要敏感);
③ classify 快。**classify 是 eval 探针、不是生产路由器**;生产路由永远是原生 decompose。

**ADR0016 #3 的落点 = `decompose` 档**:它 `import` 原生那几个常量(`_SYSTEM_PROMPT`/`_USER_TEMPLATE`/
`_format_roster`/`_normalize_assignee_choice`),测的就是**生产里真在跑的那段原生 prompt**,原生升级自动跟随、不漂;
hermes 不在 path(裸机)则回退 classify 并**打印告警**。实测:取"根任务主 assignee"只有 ~40%(取到规划者,
指标错配);改 **UNION 召回 → 全量 77.8%**(probe-200),和 classify 的 80% 相当、瓶颈是**同一批 gtm owns 重叠**
——印证"原生路由本身没问题,卡在团队设计债"。(注:早先 40 条子集 union 高达 92%,因恰为干净角色,非代表值。)

## 文件地图

```
team/eval/
├── gate.py                      # ★回归门:跑 score_native,acc >= floor 才退 0
├── adapters/
│   ├── score_native.py          # 路由打分器:classify(默认/gate,精确+混淆)| decompose(#3 忠实原生 prompt,UNION)| native
│   └── to_batch.py              # probe.csv → 原生 batch_runner 的 jsonl(用原生引擎跑真 profile)
├── probe-200.csv                # 主标注集:176 道口水话 task→expected_role(23 角色,资产)
├── probe-20.csv / probe-team.csv# 小集 / 角色车道集(资产)
├── gen_team_probe.py            # 用 brain 模型生成大规模口水话探针(再标注)
├── bench/
│   ├── clinc_bench.py           # 机制锚:CLINC150(英,150路+OOS)对标 SOTA
│   └── massive_bench.py         # 机制锚:MASSIVE zh-CN(中,60路)对标 SOTA
└── validators/                  # 执行式真值(不用 LLM 裁判),与路由正交
    ├── dev.sh / qa.sh / security.sh / mongolist.py
    └── fixtures/                # mongolist 蒙文 shaping 真值对照表
```

## 怎么跑

**① 原生路由打分(日常数,经 cli-proxy-api proxy):**
```bash
cd team/eval
python3 adapters/score_native.py probe-200.csv                 # classify(默认):准确率 + 低 recall + 混淆矩阵
python3 gate.py                                                  # 同上 + floor 门禁(CI / 改完自测)
OC_SCORE_MODE=decompose python3 adapters/score_native.py probe-200.csv  # 保真档:忠实原生 prompt + UNION(慢,~92%)
```
读环境:`OC_ROUTER_LLM_BASE`(默认 `127.0.0.1:8317/v1`)、`OC_ROUTER_LLM_MODEL`(默认 `brain-model`)、
`OC_ROUTER_LLM_KEY`。模型经 **cli-proxy-api 计量/LKEAP 合法通道,非 OAuth**。需先 `team/scripts/install-team.sh`
生成 `.gen/profiles/*/profile.yaml`(路由面)。

**② 用原生 batch_runner 引擎跑(最保真,需容器 + 真 profile):**
```bash
python3 adapters/to_batch.py probe-200.csv probe.jsonl     # 转原生 jsonl
# 再把 probe.jsonl 交给 hermes 的 batch_runner(并行 + checkpoint + 轨迹),评 assignee
```

**③ 机制锚(验证路由【引擎】对标 SOTA,标签≠我们角色):**
```bash
python3 bench/clinc_bench.py      # 英:in-scope 92% · OOS 56%(SOTA ~95% / 40-88%)
python3 bench/massive_bench.py    # 中:86%,踩微调 SOTA(~85-88%)
```

**④ 重新生成探针:**
```bash
python3 gen_team_probe.py         # brain 模型生成口水话集 → probe-200.csv
```

## 诊断分层(准确率低时按层定位)

1. **机制层**(`bench/`):基准就低 = 引擎/模型问题,不是团队设计。当前中英文都到 SOTA,引擎没问题。
2. **真路由层**(`score_native`):某角色 recall 低且**被固定误判成另一个角色** = **团队 owns 重叠**
   (团队设计债,**加路由提示无效**,得改角色边界——创始人决策)。
3. 当前瓶颈 = `gtm 集群`(marketing-lead/market-researcher/growth/social-media/seo/content-writer)
   + `architect↔researcher` + `dev↔pm` 的 owns 压线。原生路由实测 **~80%**;
   **owns 清晰的角色(frontend/qa/devops/finance/support/code-reviewer…)8/8**。

> ⚠️ **进化评估实测**:盲目让模型"把描述全重写成互斥" → 反而 80→75 降分;**瓶颈是角色设计重叠不是措辞**,
> 任何描述重写必须先过 `score_native` 验证再留。详见 [`docs/learning-routing-eval-evolution.md`](../../docs/learning-routing-eval-evolution.md)。

## 设计纪律

- **路由器、评测引擎都不自造**:路由 = 原生 `kanban_decompose`;引擎 = 原生 `batch_runner`。这里只放探针资产 + 两个薄 adapter + 回归门。
- **混淆矩阵是调试镜,不是 KPI**——不对非对角线做梯度优化(防 Goodhart)。
- temp=0 仍有 ±2-3 分 run-to-run 噪声(小集),用 probe-200 更稳。

> 历史设计(promptfoo + 自造 router + anchor 漂移子系统)见 `docs/team-eval-system-research.md`,
> **已被 ADR 0016 取代**;那套 harness 已删。
