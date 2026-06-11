# team/eval — 原生路由评测(ADR 0016:复用原生 `kanban_decompose` + `batch_runner`)

> **ADR 0016 后这里彻底转向原生**:不再有自造路由器(`router_provider`)、不再有自造离线 harness
> (`run_local` / promptfoo / anchor 漂移子系统)。角色 = 原生 Hermes profile,路由 = 原生
> `kanban_decompose`(按每个 profile 的 `description` 把任务匹配到 assignee)。这里只剩**两件薄事**:
> ① 把原生路由跑在我们的标注探针上打分(`adapters/score_native.py`);② 把探针喂原生评测引擎
> `batch_runner`(`adapters/to_batch.py`)。评测引擎、路由器都不自造。
>
> ✅ **一键回归门(改完任何东西先跑):**
> ```bash
> cd team/eval && python3 gate.py        # 跑原生路由评测,准确率 >= floor(默认 75%)才绿
> ```

## 它测什么

原生 `kanban_decompose` 读 `profile.yaml.description` 路由(`hermes_cli/kanban_decompose.py:87`)。
描述由 `team/scripts/gen-profiles.py` 从 roster 的 `does/owns/does_not` 生成。所以这里测的就是
**"原生路由 + 我们的角色描述",在我们标注的真实任务上对不对** —— 全程没有 OC 自造路由器。

## 文件地图

```
team/eval/
├── gate.py                      # ★回归门:跑 score_native,acc >= floor 才退 0
├── adapters/
│   ├── score_native.py          # 复刻 kanban_decompose 路由调用,在 probe 上算 准确率/per-role recall/混淆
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
python3 adapters/score_native.py probe-200.csv      # 总准确率 + 低 recall 角色 + 混淆(非对角线=该收紧的描述)
python3 gate.py                                       # 同上 + floor 门禁(CI / 改完自测)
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
