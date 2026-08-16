---
type: reference
status: blueprint
source: https://arxiv.org/pdf/2304.03442
tags: [reference, blueprint, reflection]
---
# Generative Agents(Stanford)

🔵 **蓝本**(借算法)· arXiv 2304.03442 §4.2。

## 我们借什么算法
- **reflection 三步蒸馏**:取最近 ~100 条 → 让 LLM 提 3 个最显著问题 → 用其检索相关记忆(含旧 reflection)综合出 insight,**且 insight 引用来源 id**。
- **检索打分**:recency(指数衰减 0.995)+ importance(poignancy 1–10)+ relevance(cosine),归一化等权求和。

## 映射到本库
本库蒸馏逻辑 + 检索排序的公式来源。insight 引用 event id 与本库 frontmatter `links:` 回指天作之合(可溯源 + 可 `superseded` 折叠)。
