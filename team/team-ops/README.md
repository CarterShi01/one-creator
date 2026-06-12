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

> 闭环:seat-validator(静态,看结构)flag 候选重叠 → `routing/score_native` 混淆矩阵(动态,看行为)
> 确认哪个真咬人 → 演化(合并 / `boundary:` 字段 / sharpen 描述)→ 重新生成 → 再测。两个 owns 检测器
> **同属本层、是一个环的两步**,不再跨目录重叠。

## 当前真瓶颈 = 团队设计债

机制不是问题(原生路由已 SOTA:`routing/bench` clinc 92% / massive-zh 86%);瓶颈是**角色 `owns` 重叠**
(gtm 集群、researcher↔market-researcher、dev↔pm 压线),路由再准也被边界模糊拖累。team-ops 就是还这笔债的闭环。

## 目录

```
team/team-ops/
├── README.md
├── seat-validator.py   (待建)  静态 owns 去重 + skill.targets⊇hand —— 设计时、零 LLM、pre-commit
├── patterns.md         (待建)  6 模式词汇(供 decompose 选拓扑;现 spawn 仅覆盖 2/6)
└── routing/            路由/设计遥测(团队健康环的传感器;从 team/eval 迁入)
    ├── score_native.py  gate.py  to_batch.py  gen_team_probe.py
    ├── probe-*.csv  *-result.json(gitignored)  eval-history.jsonl(gitignored)
    └── bench/           引擎锚(clinc/massive)= 旁路诊断,服务路由归因
```

## 计划组件(优先级)

1. **seat-validator**(← 先做)— harness Phase 3-0 去重判据 → `owns` 集合重叠检查:
   完全包含→禁建复用 · 部分可一般化→合并 · 有意特化→须显式 `boundary:` 辩护 · 完全不同→放行;
   并收 ADR-0014 废弃的 `skill.targets⊇hand`。读 `roster.yaml`,两两算重叠,作**独立设计门**(不混进路由分)。
2. **`roster.yaml` 加 `boundary:` 字段** — 有意特化的重叠对必须声明消歧;`gen-profiles` 写进描述 → sharpen
   路由面、压低 `routing/` 混淆矩阵 off-diagonal(连接静态校验 ↔ 动态遥测的桥)。
3. **patterns.md** — 6 模式词汇文档化。
4. **team-architect**(推迟)— 24 角色手写够用,~75 人 super-team 再做。

## 方法论来源

- `team/reference/harness`(revfactory,pin `cceac68`)— 6 模式 + 4 轴分离判据 + 去重表 + skill-writing/testing 指南。
  harness 是**一个闭环**(设计→生成→验证→演化),team-ops = 它在 Hermes `roster.yaml` 上的落地。
- 决策记录草案:`docs/adr/0017`(起草中;最终边界以本 README 为准,ADR 待对齐)。
