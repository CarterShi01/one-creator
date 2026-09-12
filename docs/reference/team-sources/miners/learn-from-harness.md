---
name: learn-from-harness
description: 从 docs/reference/team-sources/harness 挖 6 种团队拓扑模式 + with-skill/baseline A/B 技能测试法的方法(每次学习沉淀于此)。当要定 OC 团队拓扑决策、或深化 skill 评估门(A/B)时用。
license: Apache-2.0
metadata:
  provenance: {derived_from: harness, via: repo-learn}
  hermes:
    tags: [system, team-ops, reference-miner]
---

# learn-from-harness — 从 revfactory/harness 挖拓扑模式 + 技能测试法

## 源速览
- **mined_for**:双面 **team-ops-method**(6 团队拓扑)+ **eval-method**(A/B 技能测试)。**status**:concepts-borrowed。**license**:Apache-2.0。
- 上游:`github.com/revfactory/harness`(镜像 `docs/reference/team-sources/harness/`,ref cceac68)。
- 一句话:从领域描述**自动生成**团队定义 + skill 的 CC 插件,用 6 种架构模式。⚠️**单作者 + 研究 n=15 作者自测 + 纯 CC-native**——借方法论,别信数字、别当权威。
- ⚠️注意:OC 的 team-ops 本来就借 Anthropic「harness」方法论当操作面(见 team-ops-harness),此源是**深化**,非首次。

## 🔍 搜索方法(怎么在这个 repo 里找)
### 面 team-ops-method(→ 治理)
- `skills/harness/references/agent-design-patterns.md`(6 拓扑:Pipeline / Fan-out-Fan-in / Expert-Pool / Producer-Reviewer / Supervisor / Hierarchical-Delegation)· `skills/harness/references/team-examples.md` · `skills/harness/SKILL.md`(Agent-Teams vs Sub-agents 决策树)。
### 面 eval-method(→ 验证)
- `skills/harness/references/skill-testing-guide.md` —— with-skill vs baseline A/B、assertion 打分、specialist grader/comparator agent、iteration workspace(`iteration-N/eval-*/with_skill/`)、trigger 20-query 校验(description 优化)。

## 🔗 融合方法(怎么映进 OC team 协议)
### 面 team-ops-method → ADR   [**proposal-only**]
- 借 6 拓扑**模式名 + 执行模式决策判据**进 ADR(如「团队拓扑选择」)。⚠️**非 1:1 映 OC roster**:harness 是 prescriptive 预生成团队,OC team-ops 是 descriptive 治理(描述角色→路由→演化);模式启发决策逻辑,不直接组合。
### 面 eval-method → skill-eval-gate   [**proposal-only**]
- 借 with-skill/baseline A/B + assertion 打分 + trigger holdout 校验的**方法**(非实现)进 `oc_app/capabilities/team/skills/skill-eval-gate.md` + 评估工作区结构。
- **SKIP**:+60% 质量宣称(预印本、n=15 作者自测,未第三方复现)· `harness-100` 实例(是实例非模式)· CC CLI 专属标记(`:harness`/`/plugin install`)· 多语 README。

## 📓 沉淀日志(历次学习的决策/坑/映射规则)
- 2026-07-01 首次建档(五手勘察):定 mined_for=team-ops-method + eval-method;两面均 proposal-only(改 team-ops/eval 代码=只提案)。批判点:prescriptive≠descriptive、n=15 作者自测别信数字、纯 CC-native。此源深化 OC 既有的 harness 方法论消费。

## 流程
1. 从 source registry 读取 Harness repository/ref，在仓库外临时目录取得对应版本。
2. 按【搜索方法】读 references 两文件。
3. 按【融合方法】→ 提 ADR(拓扑)+ 深化 skill-eval-gate(A/B),均不自改 pipeline,带 provenance。
4. 把新映射/坑追加进【沉淀日志】。
