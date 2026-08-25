---
name: learn-from-hermes-paperclip-adapter
description: 从 docs/reference/team-sources/hermes-paperclip-adapter 挖 profile 装配/解析的 4 个模式(双源解析/config schema/home 隔离/stdout 解析)。当要设计 Agent Profile 编译、Distribution target adapter、手 home 隔离或输出解析时用。
license: MIT
metadata:
  provenance: {derived_from: hermes-paperclip-adapter, via: repo-learn}
  hermes:
    tags: [system, team-ops, reference-miner]
---

# learn-from-hermes-paperclip-adapter — 从官方 Nous 适配器挖物化模式

## 源速览
- **mined_for**:单面 **materialize-method**(4 个 profile 装配/解析模式)。**status**:concepts-borrowed。**license**:MIT(官方 NousResearch、npm 发布,窄而实、可信)。
- 上游:`github.com/NousResearch/hermes-paperclip-adapter`(镜像 `docs/reference/team-sources/hermes-paperclip-adapter/`,ref 937ea71)。
- 一句话:把 Hermes Agent 封装成 Paperclip 编排面的 wrapper——**wrapper 架构本身 OC 不用**(OC 是 subsystem-internal 集成),但它的 **4 个物化/解析模式**可借。

## 🔍 搜索方法(怎么在这个 repo 里找)
### 面 materialize-method(→ 编译器/物化)
- ①**双源 skill 解析**:`src/server/skills.ts:buildHermesSkillSnapshot` —— 扫两个目录(Paperclip-managed + `~/.hermes/skills/`),解析 YAML frontmatter,按 precedence 合并、发 warnings、出统一 snapshot。
- ②**JSON profile schema + 类型化 config**:`src/server/execute.ts` —— 40+ config 字段(model/timeoutSec/toolsets/worktreeMode/persistSession/env),prompt 模板里有条件段。
- ③**per-agent home 隔离**:`src/server/skills.ts:resolveHermesHome` —— config→env→path 解析用户目录,尊重 `$HOME` override。
- ④**stdout→结构化解析**:`src/ui/parse-stdout.ts` —— 正则抽取(去 kaomoji、verb→tool 映射、duration),吐 `TranscriptEntry` 对象供 UI 渲染。

## 🔗 融合方法(怎么映进 OC team 协议)
### 面 profile-compile-method → Agent Profile / Distribution ADR   [**proposal-only**]
- 4 模式各写成 OC Profile 编译或 target adapter 的设计建议(**不是数据、不自改代码**):
  - 双源解析 → OC 若有「多来源 skill 合并」(如 core/skills + 手商店)时的 precedence 纪律。
  - config schema → OC profile 装配的类型化 config 规范(Agent Profile compile)。
  - home 隔离 → 对齐 OC 已有的 per-profile 手隔离(CLAUDE_CONFIG_DIR 等,见 workmode-per-profile)。
  - stdout 解析 → 把非结构化手输出转结构化事件的策略(OC worker adapter/座舱可用)。
- **SKIP**:Hermes 专属 tool verb 映射、Paperclip API webhook、8-provider model 路由(OC Anthropic-native)。**记住:模式可借、wrapper target 不借**。

## 📓 沉淀日志(历次学习的决策/坑/映射规则)
- 2026-07-01 首次建档(五手勘察):定 mined_for=单面 materialize-method(非 resource/team-ops);4 模式带 file 靶子;定「模式可借、wrapper 架构不借」(OC 内嵌 Hermes 非适配器封装)。官方 Nous、窄、低风险。

## 流程
1. `docs/reference/team-sources/sync-source.sh hermes-paperclip-adapter` 刷镜像。
2. 按【搜索方法】开那 4 个 src 文件看模式。
3. 按【融合方法】→ 向 Agent Profile 或 Distribution 提 ADR(不自改 pipeline),带 provenance。
4. 把新映射/坑追加进【沉淀日志】。
