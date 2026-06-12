# team/team-ops — 团队健康闭环(team-as-code 的「这支队对不对」)

> **一句话**:`roster.yaml` 是"这支队是谁",`team-ops/` 是"**怎么让这支队保持设计正确**"——
> 设计、校验、**测路由**、演化班底的整个闭环。元层:它作用于 roster,不是 roster 里的一个角色。

## 边界(★定盘):测团队 vs 测工作

切割点不是"测 vs 改"(那会把控制环拦腰斩),而是 **测的是『团队』还是『工作』**:

| | **team-ops/**(本层) | **team/eval/** |
|---|---|---|
| 交付物 | **一个结构正确、把活派对地方的团队** | **一次任务被手正确执行** |
| 含 | 设计(patterns/4 轴)+ 去重(seat-validator 静态)+ **路由遥测(routing/:score_native/bench 动态)** + 演化 | 执行真值核验(`validators/`:dev/qa/security/mongolist) |
| 性质 | 团队健康闭环(设计+诊断同一个 owner) | **独立**核验产出(独立性是其价值) |

**为什么路由遥测在这儿、不在 eval**:`score_native` 测的是"我们的 roster 路由准不准",它 docstring 自己写
`off-diagonal = team-design debt`——它是**设计诊断**,不是产出核验。设计的传感器(score_native)和执行器
(改 roster)必须同一个 owner,就像恒温器里温度计 + 加热在同一个盒子。`eval/` 只留"测工作"的那半(执行
独立核验),独立性正好该留给它。

> ⚠️ **全原生(关键修正)**:`owns/does_not` 是 OC 自立概念、非原生(原生 Hermes/CC/harness 都只有
> `description`),已退役。**边界表面 = `roster.description` 文本**(边界用 【交付物】/【不做】 写进描述本身)。
> 因此**重叠是语义的,不是结构的**——靠 `routing/score_native` 混淆矩阵判,**没有 owns 代数校验器**。

> 闭环:写清各角色 `description` → `routing/score_native` 混淆矩阵 flag 哪两个描述被路由混淆 →
> 演化(合并 / sharpen 描述)→ 重新生成 → 再测。harness 也这么干(它 Phase 3-0 去重靠 LLM 判描述重叠,无 owns)。

## 当前真瓶颈 = 团队设计债

机制不是问题(原生路由已 SOTA:`routing/bench` clinc 92% / massive-zh 86%);瓶颈是**部分角色描述边界糊/不够区分**
(gtm 集群、researcher↔market-researcher、dev↔pm 压线 —— 且多数 gtm 角色描述太薄),路由再准也被描述含糊拖累。

## 目录

```
team/team-ops/
├── README.md
├── patterns.md         ✅      6 模式协作拓扑词汇(设计时;靠描述+spawn+decompose 涌现,不加字段)
└── routing/            路由/设计遥测(团队健康环的传感器;从 team/eval 迁入)
    ├── score_native.py  gate.py  to_batch.py  gen_team_probe.py
    ├── probe-*.csv  *-result.json(gitignored)  eval-history.jsonl(gitignored)
    └── bench/           引擎锚(clinc/massive)= 旁路诊断,服务路由归因
```

## 计划组件(优先级)

1. **描述编写纪律 + 混淆矩阵驱动演化**(← 核心,全原生)— 给每个执行型角色写清、互相区分的
   `description`(边界用 【交付物】/【不做】 写进描述);`routing/score_native` 混淆矩阵指出哪些描述被混淆,
   据此 sharpen/合并,再测。**这取代了原计划的 owns-去重 seat-validator**(owns 已退役)。
   残留的零-LLM 结构检查极薄:执行型 leaf 角色必须有非空 description(原生自身也标 `⚠ undescribed`)。
2. **描述消歧(写进 description,不加新字段)** — 混淆矩阵揪出的重叠对(如 researcher↔market-researcher),
   直接在各自 `description` 里写明分界(谁管什么、不管什么),**不再引入 `owns`/`boundary` 这类结构字段**
   (那是 owns 同款非原生抽象)。改完 → regen → 看 off-diagonal 降没降。
3. ~~**patterns.md** — 6 模式词汇文档化~~ ✅ 已写(`patterns.md`:6 模式 × Hermes 落地 + 4 轴分离判据)。
4. **team-architect**(推迟)— 24 角色手写够用,~75 人 super-team 再做。

## 方法论来源

- `team/reference/harness`(revfactory,pin `cceac68`)— 6 模式 + 4 轴分离判据 + 去重表 + skill-writing/testing 指南。
  harness 是**一个闭环**(设计→生成→验证→演化),team-ops = 它在 Hermes `roster.yaml` 上的落地。
- 决策记录草案:`docs/adr/0017`(起草中;最终边界以本 README 为准,ADR 待对齐)。
