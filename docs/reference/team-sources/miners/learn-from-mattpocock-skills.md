---
name: learn-from-mattpocock-skills
description: 从 docs/reference/team-sources/mattpocock-skills 挖工程/生产力纪律 skill(角色无关→tier:0,领域相关→profile)+ invocation 分类学 + skill 质量规范的方法(每次学习沉淀于此)。当要填 tier:0 基础 skill、定 skill 组织/暴露方式、或收窄 skill 写作标准时用。
license: MIT
metadata:
  provenance: {derived_from: mattpocock-skills, via: repo-learn}
  hermes:
    tags: [system, team-ops, reference-miner]
---

# learn-from-mattpocock-skills — 从 Matt Pocock 的 skill 挖纪律 + 分类学 + 规范

## 源速览
- **mined_for**:双面 —— **resource(skill)** + **team-ops-method**。**status**:concepts-borrowed。**license**:MIT(可直接 copy)。
- 上游:`github.com/mattpocock/skills`(镜像 `docs/reference/team-sources/mattpocock-skills/`,ref ca85062)。36 skill,扎根 DDD/TDD/Ousterhout 深模块/XP。
- 一句话:『给真工程师的 skill』——小·可组合·反重流程(合 glue-only)。**⚠️非 CC 独有**(README:works with any model + `.agents/` 中性格式 + `skills.sh` 多 agent);**内容本就 L1 中性**,OC 的 IR+adapter 自动投到手。★真正的宝不是 36 个 skill,是**两个方法论**(见融合面②)。

## 🔍 搜索方法(怎么在这个 repo 里找)
### 面① resource(skill)(→ core/skills)
- `skills/<bucket>/<name>/SKILL.md`。bucket:`engineering/`(工程)· `productivity/`(通用工作流)· `misc/`(杂)· `personal/`(Matt 私用)· `in-progress/`(不稳)· `deprecated/`。
- **判 tier:0 vs profile 的关键问**:「这 skill 是不是**每只手不管什么角色都受益**?」是→tier:0;否(要特定角色/领域)→绑对应 profile。⚠️`tdd` 不是 tier:0(工程专属,产品 profile 不需要)。
### 面② team-ops-method(→ 治理/规范)
- **invocation 分类学**:`README.md` 的 "Reference" 段(user-invoked vs model-invoked 一轴切 + 组合律 + router)。
- **skill 质量规范**:`skills/productivity/writing-great-skills/SKILL.md` 全文 + 其 `GLOSSARY.md`。

## 🔗 融合方法(怎么映进 OC team 协议)
### 面① resource(skill) → core/skills(**self-serve**;按角色相关性分层)
- **tier:0(角色无关货架,ADR 0051)**:`grilling`/`grill-me`(对齐任何计划)· `handoff`(会话交接)· (`teach`?)。装手全局、不逐角色 bind。
- **profile 绑定(领域/角色专属,非 tier:0)**:engineering→`tdd`/`diagnosing-bugs`/`domain-modeling`/`codebase-design`/`improve-codebase-architecture`/`prototype`/`implement`;pm/product→`to-prd`/`to-issues`/`triage`。
- 直接 copy 内容(MIT),走 0046 promote(人工评审)+ provenance。**⚠️先审与 oh-my-hermes 现装 skill 重叠**(别撞)。CC 味包装(slash 名/CLAUDE.md)是源格式,projector 剥。
- **SKIP**:`personal/`·`in-progress/`·`deprecated/`·Matt TS 课专属(`migrate-to-shoehorn`/`scaffold-exercises`)·`setup-matt-pocock-skills`·`ask-matt`(OC 有自己路由);`git-guardrails-claude-code`/`setup-pre-commit` 概念可移植到 OC 门、不直接装。
### 面② team-ops-method → 治理/规范(**proposal-only**)
- **A. invocation 分类学 → skill 加 `invocation: user|model` facet**(★非新 kind):
  - user-invoked=编排入口(你打命令触发·零 context load·花 cognitive load);model-invoked=可复用纪律(带 description·agent 自触·占 context)。组合律:user 可调 model,不调 user;多到记不住→router。
  - **`command` 不是新 kind**:它 =(a)`invocation: user` 的 skill + (b)每手投影面(user-invoked skill → CC `/命令`.md / Gemini `.toml` / Codex prompt),归 **materialize(projector + hands.yaml projection)**,不进 kind(守 kind 收敛)。hooks 同理=每手 ambient 机制(hands.yaml `ambient` + 降级),非 kind。
- **B. `writing-great-skills` → yao 的并行 rubric(待对比测试)**:精瘦规范(predictability 根德 / 信息阶梯 step→in-ref→ext-ref / completion criterion 可检查+穷尽 / progressive disclosure / context-load vs cognitive-load 双成本 / granularity)。**建并行版**,不替换 yao 8 维,后期 A/B 定谁进 skill-eval-gate。

## 📓 沉淀日志(历次学习的决策/坑/映射规则)
- 2026-07-01 首次建档(深调研):纠正「CC 独有」——它 model-agnostic。定三条:① resource 按**角色相关性**分层(tier:0 角色无关 vs profile 领域专属,tdd≠tier:0);② invocation 分类学 → `invocation` **facet 非新 kind**,command=user-invoked skill 的每手投影面(归 materialize);③ writing-great-skills 作 yao **并行 rubric**待 A/B(创始人定)。研究实证:custom command 已近业界标准(CC/Codex/Gemini/Cursor/OpenCode 都有,格式各异 .md/.toml)→ 正好由 projector 吸收格式分歧;hook 不均(CC 最全 26 事件、Codex/Copilot/Kiro 有、Gemini/Cursor 弱)→ OC 的 ambient 降级路子对。

## 流程
1. `docs/reference/team-sources/sync-source.sh mattpocock-skills` 刷镜像。
2. 按【搜索方法】:resource 面按「角色无关?」分 tier:0/profile;team-ops 面读 README Reference + writing-great-skills。
3. 按【融合方法】:tier:0/profile skill 走 0046 promote(人工评审,先审 oh-my-hermes 重叠);invocation facet + rubric 走提案。
4. 追加【沉淀日志】。
