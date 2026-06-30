---
name: learn-from-yao
description: 从 team/reference/yao-meta-skill 挖 skill 治理方法论(8 维 rubric/maturity/eval-lab)、融进 OC 评估门与治理的方法(每次学习沉淀于此)。当要建/改 skill 入册评估门(E10)、或重估 OC skill 治理时用。
license: MIT
metadata:
  provenance: {derived_from: yao-meta-skill, via: repo-learn}
  hermes:
    tags: [system, team-ops, reference-miner]
---

# learn-from-yao — 从 yao-meta-skill 挖 skill 治理方法论

## 源速览
- **mined_for**:`methodology`(skill 治理:maturity 层级 + 8 维加权评分 + eval-lab + promotion-policy + metadata-only 遥测)。**status**:concepts-borrowed(借概念,**不 vendor 运行时**)。
- 上游:`github.com/yaojingang/yao-meta-skill`(镜像 `team/reference/yao-meta-skill/`)。
- 一句话:它是"怎么把一个 skill 造好/评好/治好"的方法论库——**不是 role/division 源,不是现成 skill 源**,是**方法论源**。它的产出落进 OC 的**评估门(E10)+ 治理词汇**,不是某个角色。

## 🔍 搜索方法(怎么在这个 repo 里找)
- **组织约定**(yao 仓库):`SKILL.md`(主入口)· `evals/`(trigger/packaging 检查 + promotion-policy 规则 + route-confusion fixtures)· `references/`(设计规则/评测指南/质量 rubric)· `scripts/yao.py`(~40 命令 CLI)+ `judge_blind_eval.py`/`run_description_optimization_suite.py` · `schemas/` · `skill_atlas/`(多 skill 目录)· `registry/`(包元数据/审计)· `reports/`(评测/治理评分产物)。
- **挖什么文件**:① rubric 权重 → `references/` 的质量 rubric + README;② eval 方法 → `evals/` + `judge_blind_eval.py`;③ maturity 档 → README 的 archetype 说明(scaffold/production/library/governed)。
- **噪音/陷阱**:① yao 很重(40 命令 CLI/16 门禁/IR-adapter/HTML 报告)——**只借概念,别照搬机器**;② 它是"出版者"工具(给对外发布 skill 用),OC 是"消费者",**不需要它的 release-lock/claim-guard/portability-adapter**;③ 它是单作者仓库,**别依赖其代码、只取思想**(撞 OC"不锁死")。

## 🔗 融合方法(怎么映进 OC team 协议)
- **8 维 rubric → OC 的 E10 入册前评估门**:裁剪 yao 的加权评分(eval/测试 20% · 方法论 15% · 工具链 15% · 治理 15% · 可移植 10% · 上下文 10% · 可靠性 10% · 上手 5%)成 OC 评估门的打分维度。OC 量小、消费侧,**砍掉出版相关维度**,保留与"能不能装到我手上"相关的。落进 `team/core/skills/skill-eval-gate.md`。
- **eval 方法 → 评估门的打分协议**:借 trigger-eval(holdout)+ judge-backed blind eval 的思路,做成"subagent 在 sandbox/holdout 上打分 → keep/block/promotable"。
- **maturity 档 ⚠️ 不照搬**:yao 的 `scaffold/production/library/governed` 是**作者侧成熟度**;OC 已有自己的 `tier`(= Debian Priority,声明本质层级,ADR 0051)——**两者不是一回事,别混**。yao maturity 可作"评估门给 candidate 打的成熟度建议"的参考,但 OC 的轴是 tier(声明)+ usage(实测),不引入 yao 的四档。
- **落点**:methodology → 产出 **OC 工件**(`skill-eval-gate.md` 的 rubric + 协议),**不进 roster、不走 skill promote 管道**(它本身就是 promote 管道的门)。带 `metadata.provenance.derived_from: yao-meta-skill`。

## 📓 沉淀日志(历次学习的决策/坑/映射规则)
- 2026-06-30 首次建档:确认 mined_for=methodology(非 skill/role);定下三条——① 8 维 rubric 裁剪进 E10 评估门(砍出版维度);② yao maturity ≠ OC tier,**不照搬四档**;③ 只借概念不 vendor 运行时(单作者仓库 + 出版者工具 + 不锁死)。E10 评估门 rubric 蓝本取自此。

## 流程
1. `team/reference/sync-source.sh yao-meta-skill` 刷镜像。
2. 按【搜索方法】:扫 `references/` + `evals/` + README 取 rubric/eval 方法/maturity 说明。
3. 按【融合方法】:裁剪 8 维 rubric → 更新 `skill-eval-gate.md` 的打分维度 + 协议;**不碰 OC tier 轴**。
4. 落点:产出 `skill-eval-gate.md`(OC 工件),记 provenance。
5. 把新方法/坑追加进【沉淀日志】。
