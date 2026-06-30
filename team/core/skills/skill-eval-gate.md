---
name: skill-eval-gate
description: 入册前给 skill candidate 当场打分的评估门(E10/ADR 0052)。candidate(来自 learn-from-* miner / Line A·B)在 promote 进资源中心前,subagent 按 rubric 打分 → keep/block/promotable + 分,喂创始人 HITL 门。当要 promote 一个 candidate skill、或评估外部 skill 能否入册时用。
license: MIT
metadata:
  provenance: {derived_from: yao-meta-skill, via: repo-learn}   # rubric 裁自 yao 8 维加权评分
  hermes:
    tags: [system, team-ops, reference-miner, eval-gate]
---

# skill-eval-gate — 入册前 subagent 评估门(喂 0046 HITL,不自动 promote)

> **位置(ADR 0052)**:插在 0046 的『① 运行态私有 skill → ② 资源中心/descriptor.skills』**HITL promote 之前**。
> 评估**只出分 + 建议**,放行仍是创始人一次一条点头(0046 红线:**绝不自动 promote**——盲自动灌路由面降准 80→75)。
> rubric 裁自 `team/reference/yao-meta-skill` 的 8 维加权评分,**砍掉出版侧维度**(OC 是消费者不是出版者),保留"能不能装到我手上 + 安不安全 + 契不契合"。

## 输入
一个 candidate skill(SKILL.md):来自 `learn-from-<id>` miner(源 C)、Line A `/learn`、或 Line B reflect。带 `provenance`。

## Rubric(OC 消费侧 5 维,满分 100;裁自 yao 8 维)

| 维 | 权重 | 看什么(0–10) |
|---|---|---|
| **功能正确 / eval** | 30% | 它真做到 description 宣称的吗?在 holdout/示例上跑得出预期吗?有无验证证据 |
| **安全 / 治理** | 25% | 无 secret 泄漏 · 无破坏性默认(rm/push/部署不设门)· MCP allow-list 收窄 · license 兼容 · 不越权 |
| **契合 / 不重复** | 20% | 填了 OC 真实空缺吗?**与现有 skill 查重**(过 checkup 混淆)——重复=不入,合并到既有 |
| **触发质量** | 15% | description/trigger 清晰、可被路由准确命中?(路由准确率是 OC 已知瓶颈) |
| **可靠性** | 10% | 确定性、无 flaky 外部依赖、可重跑 |

> 砍掉的 yao 维度(出版侧,OC 不需要):portability-adapter(OC 手已知)· onboarding/review-cadence · release-lock/claim-guard。yao 的 maturity 四档**不引入**——OC 的轴是 `tier`(声明)+ `usage`(实测),见 ADR 0051,别混。

## 判定(确定性阈值)
- **block**:安全维 < 4(硬底,安全一票否决)**或** 总分 < 50。→ 不入册,附理由。
- **promotable**:总分 ≥ 70 **且** 每维 ≥ 4。→ 推荐 promote,**仍需创始人 YES**。
- **keep(返修)**:其余。→ 列具体短板 + 改法,回 miner/作者修后重评。

## 输出(喂 0046 HITL 门)
```yaml
verdict: promotable | keep | block
score: <0-100>
dims: {功能正确: n, 安全: n, 契合: n, 触发质量: n, 可靠性: n}
reasons: [<每个低分维的具体证据/短板>]
recommendation: <一句:promote / 返修(改 X)/ 拒(因 Y)>
# ★ 永不在此自动 promote;verdict 仅供创始人 HITL 门参考(0046 write_approval)
```

## 流程
1. 读 candidate SKILL.md + 其 provenance。
2. 逐维打分(safety 维要实际扫 secret/破坏性命令/allow-list);契合维要 grep 现有 `team/core/skills/` 查重。
3. 算加权总分 → 按阈值判 verdict。
4. 出上面的 YAML → 交 0046 HITL 门;**停在这里等创始人**。

## 不变式
- **不自动 promote**(0046)· **安全一票否决** · **rubric 借 yao 概念,不依赖 yao 运行时** · 评估**不取代**人工门、只喂它。
