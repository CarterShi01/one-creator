# team/team-ops — 组队方法论元层(team-as-code 的「怎么设计这支队」)

> **一句话**:`roster.yaml` 是"这支队是谁",`team-ops/` 是"**怎么把这支队设计对**"——
> 生成、校验、演化角色班底的方法与工具。元层:它作用于 roster,不是 roster 里的一个角色。

## 为什么单独一层(与邻居正交)

| 目录 | 关注点 |
|---|---|
| `roster.yaml` / `roles/` | 班底是**谁**(角色 + owns/does_not + 能力) |
| `bridge/<executor>/` | 把声明**投影到某个执行器**(CC/Codex 工作模式) |
| `eval/` | 路由面**跑分**(score_native + gate.py) |
| **`team-ops/`(本层)** | **怎么设计/校验/演化班底本身**(造谁、有没有重叠、何时合并/拆分/进化) |

OC 当前真瓶颈不是机制(原生路由已 SOTA),是**团队设计债**:角色 `owns` 重叠
(gtm 集群、researcher/market-researcher),路由再准也会被边界模糊拖累。team-ops 就是还这笔债的元层。

## 核心原则:设计时造班底 ≠ 运行时点将(两个时间尺度)

参考 `team/reference/harness`(revfactory)的方法论,但**拒绝它的 runtime 现造**——
那不复利、不可评。OC 拆成两个尺度:

- **设计时(本层)**:慢、可评、复利。生成 + 校验一个**稳定**班底(写进 `roster.yaml`)。
- **运行时(原生 decompose)**:快。从既有班底里**点将 + 连拓扑**,不现造新角色。

> 北极星是复利与不锁死(见 `CLAUDE.md`)。只有班底稳定,`eval/` 才有意义、角色才能跨任务积累。

## 计划组件(状态:规划中,seat-validator 先行)

1. **seat-validator**(← 先做)— harness Phase 3-0 去重判据落成对 `owns` 集合的重叠检查:
   完全包含→禁建复用 · 部分可一般化→合并 · 有意特化→须显式辩护 · 完全不同→放行。
   读 `roster.yaml`,两两算 `owns` 重叠,在 `eval/gate.py` 挂门。= blueprint 的 agent-ops 元层 / ADR-0014 Phase3。
2. **6 模式词汇** — Pipeline / Fan-out-in / Expert-Pool / Producer-Reviewer / Supervisor / Hierarchical;
   供 decompose 选拓扑(当前只 baked 进 `spawn: leaf/orchestrator` = supervisor+hierarchical 两种)。
3. **team-architect**(← 扩到 ~75 人 super-team 再做)— 给业务领域,产出 roster 候选条目 diff,复用 `gen-profiles.py` 物化。

## 方法论来源

- `team/reference/harness`(revfactory,pin `cceac68`)— 6 模式 + 4 轴分离判据 + 去重表 + skill-writing/testing 指南。
- 取舍详见 [`../../docs/`](../../docs/)(harness 方法论 → Hermes team 系统,待落 ADR)。
