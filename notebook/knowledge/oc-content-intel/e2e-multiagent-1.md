# OC 可借鉴评估报告 · e2e-multiagent-1

> 生成时间：2026-06-23 | 流水线步：evolve | 卡号：t_bd9daf7a

---

## ① 素材是什么

以「反模式 vs 正解」对比格式梳理多 agent 系统三大工程死路（任务过细/点对点 RPC/无中心编排者），并给出行业共识正解：**事件驱动 + 单一编排者 + 共享看板**。

---

## ② 对 OC 有没有借鉴价值

**有（印证级）**

OC 已落地的架构（Hermes 单编排 + board 单写者 + 手只投事件）与素材正解一一对应；素材的最大价值不是引入新机制，而是提供**外部行业权威佐证**，可直接用于 onboarding 说明、对外 brief 和 bridge adapter 规范。

---

## ③ 最小 glue 怎么接（具体）

不需要新 glue。但有三处显式化值得做：

**A. bridge adapter 模板加「手间禁直连」条目**

在 `docs/bridge-adapter-template.md`（或 AGENTS.md）里新增一行硬规范：

```
# 手间通信禁令
手与手之间禁止直接调用（HTTP/gRPC/函数调用均不允许）。
所有状态交换只经 board：手投 work_signal/work_report，
Hermes 读 board/events 后决定下一步编排。
外部理据：《End-to-End Multi-Agent 工程实践》反模式 2（点对点 RPC 强耦合）。
```

这把隐含在 ADR 0009/0016 里的约束**显式化**到新手第一眼能看到的地方。

**B. 设计文档 §2.5 补「行业反模式佐证」**

在 `docs/oc-system-model-and-control-plane-audit.md` §2.5（卡 4 源头 vs 通用执行后端）补一段：

```
### 行业佐证：「每卡新 agent」反模式
外部实测：任务粒度过细 → 每张子卡起一新 agent → 上下文碎片化 + token 成本随卡数线性增长。
OC 的 ADR 0010（bridge 持有 run，worker 连续处理多卡）是对此反模式的主动防御。
```

**C. 新手 onboarding 引用此素材作外部理据**

在 AGENTS.md 「为什么你不能直接写 board」小节后，加一行引用（书名/URL），给新 worker 一个"不是 OC 自说自话"的佐证。

---

## ④ OC 主轴自查

| 主轴 | 结论 | 说明 |
|------|------|------|
| Hermes 单编排 | ✅ 正向印证 | 素材正解即「单一编排者」，OC 架构完全吻合 |
| board 单写者 | ✅ 正向印证 | 素材反模式 3 = 多 writer 并发改状态，OC 硬约束已防 |
| glue-only | ✅ 不冲突 | 素材不要求自建调度器；事件驱动可复用 Hermes 原生 |
| 不锁死 | ✅ 不冲突 | 共享看板协议与具体 agent 实现解耦，手可随时换 |

**无新机制需引入，无主轴冲突。**

---

## ⑤ 处置建议

| 行动 | 优先级 | 说明 |
|------|--------|------|
| **bridge adapter 模板加「手间禁直连」** | 待办（低） | 一行注释，下次改 AGENTS.md 时顺手加 |
| **§2.5 补行业反模式佐证** | 待办（低） | 写设计文档时顺手补，无需单独 ADR |
| **新手 onboarding 加引用** | 待办（低） | 同上，随手改 |
| **本报告本身** | 归档 | 存入 notebook/knowledge/oc-content-intel/，可供对外 brief 直接引用 |

**总结：不动现有系统，三处文档待办（低优先级，随手做）。**
