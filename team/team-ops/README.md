# team/team-ops — 团队健康闭环(借 harness 方法论管原生队)

> **一句话**:`roster.yaml` 是"这支队是谁",`team-ops/` 是"**怎么持续把这支队养对**"——
> 借开源 `harness` 的团队治理方法论(复用其判断力),接到你的**原生 Hermes 队**上,自建一层薄操作面。

## 三层架构(底座复用 · 操作面自建 · 数据原生)

```
底座(复用,submodule,随上游零成本增强)
  team/reference/harness/skills/harness/{SKILL.md, references/*.md}   ← harness 纯 prompt-ware,方法论判断力
操作面(自建,薄 —— team-ops 的真核心)
  binding.md        字典:harness 概念 → Hermes + 复用类别 + N/A   ← ★心脏,你唯一长期维护的
  STEWARDSHIP.md    playbook:加/改/合角色 + 定期体检(你照着走)    ← 正脸
  patterns.md       6 模式 → spawn/decompose 绑定(定义在 harness)
  checkup.py        机械脊柱:一键体检(审计 + 跑混淆,直接能跑)   ← 唯一确定性脚本接口
数据(原生,你的)
  ../roster.yaml(角色+description) · routing/(混淆矩阵传感器)
```

**升级 = `git submodule update --remote team/reference/harness`**,方法论判断自动变好(从不拷贝、只引用)。

## 边界:测团队 vs 测工作(与 team/eval 正交)

| | **team-ops/**(本层) | **team/eval/** |
|---|---|---|
| 交付物 | 一个结构正确、把活派对地方的团队 | 一次任务被手正确执行 |
| 含 | 治理方法论(binding/STEWARDSHIP/patterns)+ **路由遥测**(routing:score_native/bench) | 执行真值独立核验(validators) |
| 性质 | 团队健康闭环(设计+诊断同一 owner) | 独立核验产出 |

## 怎么用(机械脊柱 + 判断 playbook)

```bash
# 直接能跑的接口:一键体检(审计 + 路由混淆,过噪声)
python3 team/team-ops/checkup.py --repeat 5
python3 team/team-ops/checkup.py --no-run     # 只审计,不打 LLM(proxy 不可达也行)
```
→ 出"该治理什么"报告(空/薄描述、稳定混淆、磁铁角色)→ 据报告走 [`STEWARDSHIP.md`](STEWARDSHIP.md) 的纪律
(加/改/合角色)。判断步骤复用 harness、机械步骤由 checkup/gen-profiles 做。

## 目录

```
team/team-ops/
├── README.md         本文(操作面索引)
├── binding.md        ★字典:harness→Hermes 映射 + 复用/N/A 取舍
├── STEWARDSHIP.md    playbook:加/改/合 + 定期体检 + 反馈路由表
├── patterns.md       6 模式→spawn/decompose 绑定(定义在 harness)
├── checkup.py        机械脊柱:体检(直接能跑)
└── routing/          路由/设计遥测(传感器:score_native[--repeat] · gate · bench · 探针)
```

## 核心原则(本会话挣到的)

1. **owns 已退役,全原生**:边界 = `description` 文本,不加结构字段(详见 [[routing-surface-is-description-owns-retired]] / `binding.md`)。
2. **措辞是噪声,合并是杠杆**:`checkup.py --repeat` 过噪声;稳定混淆 → 先想合并(纪律 3),sharpen 次选。
3. **复用而非吞并**:harness 的知识引用不抄;只维护薄绑定。
