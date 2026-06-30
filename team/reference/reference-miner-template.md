# reference-miner 骨架模板(ADR 0051 · E9)

> **每个学习源配一个 `team/core/skills/learn-from-<id>.md` per-source miner skill。** 它是**这个源的挖矿方法沉淀地**——
> 搜索方法(怎么在这个 repo 里找)+ 融合方法(怎么映进 OC team 协议)+ 历次决策/坑。**复制本模板,填两段方法。**
>
> 共享底座(都遵循、不从零):注册表 `team/reference/sources.yaml` · 镜像 `team/reference/<id>/` · `sync-source.sh <id>` ·
> 0046 promote 管道 · provenance 溯源。per-source skill 只装**这个源特有**的方法。

## SKILL.md 必备结构(照填)

```markdown
---
name: learn-from-<id>
description: 从 team/reference/<id> 挖 <mined_for>、融进 OC team 协议的方法(每次学习沉淀于此)。<何时用>
license: MIT
metadata:
  provenance: {derived_from: <id>, via: repo-learn}
  hermes:
    tags: [system, team-ops, reference-miner]
---

## 源速览
- mined_for:<挖什么>(skill/role/division/methodology/...)· status:<adopted/...>· license · 上游 repo
- 一句话:这个源是什么、为什么挖它

## 🔍 搜索方法(怎么在这个 repo 里找)   ← per-source 分歧①,沉淀于此
- 目录/组织约定:<这个 repo 怎么摆内容>
- 定位手段:<grep/code-index/按 frontmatter/按 division 目录...>
- 噪音/陷阱:<哪些目录别挖、哪些是过时/示例>

## 🔗 融合方法(怎么映进 OC team 协议)   ← per-source 分歧②,沉淀于此
- 映射规则:<源对象 → OC 的 role/skill/division/rubric 的转换>
- 命名/边界对齐:<改名、去重、与现有角色冲突怎么处理>
- 落点:skill→0046 promote 管道(带 provenance.via=repo-learn)· role/division→提 roster 建议(HITL)· methodology→产出对应 OC 工件

## 📓 沉淀日志(历次学习的决策/坑/映射规则)   ← 复利在这里
- <日期> <这次挖了什么、定了什么映射、踩了什么坑>

## 流程
1. `sync-source.sh <id>` 刷镜像(或确认已最新)
2. 按【搜索方法】定位候选
3. 按【融合方法】抽取 + 转换
4. 落 team/(skill 走 0046 promote;role/division 提建议;methodology 产工件),记 provenance
5. 把这次的新方法/坑追加进【沉淀日志】← 不可省,这是 per-source skill 的核心价值
```

## 纪律(承 team/reference/README.md)
- **引用不吞并**:产出落 `team/`,不回写进 `team/reference/<id>/` 内部。
- **只挖不跑**:不在 reference 跑任何服务;要跑某源 CLI 才进 `vendor/`(ADR 0049 D6)。
- **promote 永远 HITL、一次一条**(0046):miner 只出候选 + provenance,放行靠创始人点头。
