# OC 可借鉴评估报告 · AI agent 三层长期记忆架构

- **素材**:截图分享(小红书/视频号风格科普卡片),作者「AI工程笔记」
- **类型**:screenshot(VLM OCR 完整抽取)
- **入站/分析**:飞书截图 → VLM OCR → oc-content 落卡 → read+analyze 由 **claude -p 自治 worker** 完成
- **结论**:⭐ **有借鉴 —— 与 OC 使命高度吻合,且校准了 learning-loop + 点出一个真缺口**

## 它讲什么
为 AI agent 构建长期记忆的三层递进架构:
| 层次 | 机制 | 特点 |
|---|---|---|
| L1 会话内 | 上下文窗口 | 临时,会忘 |
| L2 跨会话 | 向量库 RAG | 语义召回历史 |
| L3 自进化 | 对话 → 蒸馏 → 写回技能库 | 持续积累增值 |

核心原则:**记忆可移植,不锁死在某个平台/模型**。

## 为什么对 OC 有借鉴(强相关)
- **"记忆可移植、不锁死" = OC 使命原话**(思维资产可移植、执行层随时可换)。这条素材是对 OC 主轴的外部印证。
- OC 现状映射:Hermes 原生已覆盖 **L1**(context window)+ **L3**(background_review 每~10轮蒸馏 skill、curator 每7天整理);OC 的 learning-loop **Line B(deposit→reflect→promote)正是 L3 的 glue**,方向验证正确。

## 可落地的行动项(具体,非泛泛)
1. **校准 Line B 与 Hermes background_review 节奏**:deposit 写入的片段打 `deposited` 标记,让 background_review 不重复蒸馏同一对话段 —— 避免两条 L3 机制重复劳动。
2. **L2 向量记忆缺口**:OC 的 `hermes-home/memories` 是**精选文本**靠系统提示注入,**无向量检索**,记忆增多旧条目会被截断。→ **先查 `reference/hermes-docs/` 有无 native 向量记忆**:有则启用;无则记为待填缺口(挂一个向量 MCP 服务,glue 而非自研)。
3. **红线复述**:技能/记忆蒸馏产物必须进 **hermes-home(可移植)**,绝不落手的本地 CC 记忆(不可移植 → 锁死,撞使命头号反模式)。

## OC 主轴自查
不撞主轴,反而**正向印证**:可移植记忆 = 不锁死;Line B 对齐 background_review = glue-only(复用原生、不重造);向量缺口走 MCP 服务 = glue。唯一要守的是行动项 3 的红线。

---
*OC 内容情报流水线(ADR 0042)。read/analyze 由 claude -p 自治 worker 完成(决策 A);evolve 合成。*
