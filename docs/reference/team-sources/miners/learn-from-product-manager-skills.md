---
name: learn-from-product-manager-skills
description: 从 docs/reference/team-sources/product-manager-skills 窄取填 OC pm 空白的深 PM skill(finance/AI-PM/discovery/career)的方法(每次学习沉淀于此)。当要给 OC pm 角色补深 skill 时用。
license: CC-BY-NC-SA-4.0
metadata:
  provenance: {derived_from: product-manager-skills, via: repo-learn}
  hermes:
    tags: [system, team-ops, reference-miner]
---

# learn-from-product-manager-skills — 从 Dean Peters 的 PM 库窄取深 skill

## 源速览
- **mined_for**:单面 **resource(skill)**(窄取 ~10-15 个填 OC pm 空白的深 skill)。**status**:concepts-borrowed。**license**:CC-BY-NC-SA-4.0(非商用)。
- **⚠️许可对 OC 非阻断门**:OC 非商用产品、可直接 copy 任何 skill(记忆 [[oc-not-commercial-can-copy-any-skill]])。许可只影响「若将来对外分发」的假设,不挡内部 copy/改。真 skip 理由是内容深浅,不是许可。
- 上游:`github.com/deanpeters/Product-Manager-Skills`(镜像 `docs/reference/team-sources/product-manager-skills/`,ref 2fd5402)。可信从业者(Dean Peters/Productside)。
- 一句话:52 个实战 PM skill(定位/发现/优先级/PRD/财务/职业/AI-PM),双使命=既执行又教学。**不是 drop-in 库**——窄取填空白的,别 wholesale。

## 🔍 搜索方法(怎么在这个 repo 里找)
### 面 resource(skill)(→ core/skills,窄取)
- **高价值(填 OC pm 空白,ADOPT)**:`finance-for-PMs`(7 skill / 32 SaaS 指标 + advisor,OC pm 没有)· AI-PM(`context-engineering-advisor` / `agent-orchestration-advisor`,对口 OC 多 agent)· 发现(`problem-framing-canvas`(MITRE)/ `discovery-interview-prep` / `stakeholder-mapping`)· 职业(`PM→Director→VP/CPO` readiness)。
- **中价值(ADAPT 不 wholesale)**:`prioritization-advisor`(选框架的元层,补 OC 已有 RICE/MoSCoW)· user-story/PRD/epic-breakdown(OC 已有 Given/When/Then,这些是细化)。
- **低/SKIP**:`positioning-statement` / `roadmap-planning`(工作流编排,OC 已覆盖)· 浅 listicle(`company-intel` / `eol-message` / `product-sense-interview-answer`)。

## 🔗 融合方法(怎么映进 OC team 协议)
### 面 resource(skill) → core/skills   [**self-serve**,窄取]
- 高价值直接 copy/改成 OC skill(许可非门),走 0046 promote 管道(人工评审),带 `provenance.derived_from=product-manager-skills`,过 team-ops eval + validate_roster。
- **⚠️与 OC pm 角色和谐**:user-story/PRD/prioritization 与 OC pm 现有(问题陈述 who×pain×value / RICE/MoSCoW / Given-When-Then / scope 守护)重叠 → **作 elaboration 融入 pm 现有方法,别起两套冲突的 PMO**。
- **⚠️保留教学型**:其 `CLAUDE.md` 明确警告别为省 token 剥掉 explanation(explanation 是 load-bearing 非装饰)。摄取时保住「教 why/how」的双使命。
- **⚠️解耦 Copilot-Chat**:facilitation skill 假设 Claude Desktop + 交互 chat + ZIP 上传,移植前解耦到 OC 的 skill 交付。

## 📓 沉淀日志(历次学习的决策/坑/映射规则)
- 2026-07-01 首次建档(五手勘察):**纠错**——曾据 CC-BY-NC-SA 非商用许可误判为 BLOCKED;创始人澄清 OC 非商用产品可直接 copy → 翻成真 resource(skill) 源。定窄取 ~10-15 深 skill(finance/AI-PM/discovery/career),ADAPT 不 wholesale,和谐 pm 角色、保教学型、解耦 Copilot-Chat。

## 流程
1. `docs/reference/team-sources/sync-source.sh product-manager-skills` 刷镜像。
2. 按【搜索方法】开真 skill 文件判深浅,挑填空白的 ~10-15 个。
3. 按【融合方法】→ copy/改成 OC skill,走 0046 promote(人工评审),和谐 pm 角色、保教学型,带 provenance。
4. 把新映射/坑追加进【沉淀日志】。
