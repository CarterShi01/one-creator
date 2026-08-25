# reference-miner 骨架模板(ADR 0052 · E9)

> **每个值得重复研究的学习源配一份 `miners/learn-from-<id>.md`。** 它是这个源的挖掘与评估记录；只有稳定、可调用的方法才进一步提升为 Contexture Skill。
> 搜索方法(怎么在这个 repo 里找)+ 融合方法(怎么映进 OC team 协议)+ 历次决策/坑。**复制本模板,填两段方法。**
>
> 共享底座(都遵循、不从零):注册表 `docs/reference/team-sources/sources.yaml` · 镜像 `docs/reference/team-sources/<id>/` · `sync-source.sh <id>` ·
> 0046 promote 管道 · provenance 溯源。per-source skill 只装**这个源特有**的方法。

## SKILL.md 必备结构(照填)

```markdown
---
name: learn-from-<id>
description: 从 docs/reference/team-sources/<id> 挖 <mined_for>、融进 OC team 协议的方法(每次学习沉淀于此)。<何时用>
license: MIT
metadata:
  provenance: {derived_from: <id>, via: repo-learn}
  hermes:
    tags: [system, team-ops, reference-miner]
---

## 源速览
- mined_for:<命中哪些面>(四面:resource(role/skill/mcp/cc-plugin)/ team-ops-method / materialize-method / eval-method;一源可多面)· status · license · 上游 repo
- 一句话:这个源是什么、为什么挖它

> **四面(reference 学习按『产出落哪个平面』分流,ADR 0052)**:
> **resource** = 资源公民→core(**数据面 · 自助闭环**:team-ops eval→ingest→materialize install,HITL 点头,不改代码)。
> **team-ops-method / materialize-method / eval-method** = 团队构建方法论 / 物化抽象 / 交付真值预言机 →治理/编译器/验证(**代码面 · 只提案**:出 ADR 建议改 pipeline 代码,webui 不能完成)。
> **只填这个源实际命中的面;没命中的面留空、删掉。**

## 🔍 搜索方法(怎么在这个 repo 里找)   ← per-source 分歧①,按面沉淀
### 面 resource(→core)
- 目录/定位:<公民摆在哪、按 frontmatter/division grep 怎么找>· 噪音/陷阱:<哪些是 fixture/示例/过时,别挖>
### 面 team-ops-method(→治理)     <哪些 references/evals 藏方法论;没命中删本节>
### 面 materialize-method(→编译器) <有没有更统一/抽象的物化编译写法;没命中删本节>
### 面 eval-method(→验证)         <有没有更好的交付真值预言机/validator;没命中删本节>

## 🔗 融合方法(怎么映进 OC team 协议)   ← per-source 分歧②,按面沉淀
### 面 resource → core           [**self-serve**]
- 映射规则:<源对象 → OC role/skill/mcp/cc-plugin 的转换>· 命名/去重/边界对齐:<改名、查混淆、与现有冲突>
- 落点:role→提 roster 建议(HITL)· skill→0046 promote 管道 · 全过 team-ops evaluate/vet + validate_roster,带 `provenance.derived_from=<id>`
### 面 *-method → ADR/design      [**proposal-only**]
- 裁剪成 OC 工件**建议**(不是数据入口)→ 提 ADR(带 AgDR provenance)→ 你审 → CC 改 team-ops/materialize/eval 代码。**miner 不改 pipeline,只出建议。**

## 📓 沉淀日志(历次学习的决策/坑/映射规则)   ← 复利在这里
- <日期> <这次挖了哪面、定了什么映射、踩了什么坑>

## 流程
1. `sync-source.sh <id>` 刷镜像(或确认已最新)
2. 按【搜索方法】逐命中面定位候选
3. 按【融合方法】抽取 + 转换
4. 落正式所有者：resource 面→向 `oc_app/capabilities/team` 提候选；业务规则→向 `oc_app/modules/team` 提候选；机制面→提 ADR/设计建议。均记录 provenance。
5. 把这次的新方法/坑追加进【沉淀日志】← 不可省,这是 per-source skill 的核心价值
```

## 纪律(承 docs/reference/team-sources/README.md)
- **引用不吞并**：产出进入正式所有者，不回写 `docs/reference/team-sources/<id>/`。
- **只挖不跑**:不在 reference 跑任何服务;要跑某源 CLI 才进 `vendor/`(ADR 0049 D6)。
- **promote 永远 HITL、一次一条**(0046):miner 只出候选 + provenance,放行靠创始人点头。
