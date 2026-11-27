# 工作面索引(docs/work/)

> 工作面 = 「一次改变的状态」(流量;知识面 = 系统的状态,在 ../design 等)。
> 最小粒度 = Project × WorkItem:`docs/work/<workitem-id>-<slug>/`(ADR 0081)。
> 共享 Context 在 `context/`,角色产出在 `outputs/`/`reports/`,正式交付引用在 `artifact-index.yaml`。
> 生命周期 draft→approved→in-progress→done→integrated;done 后经积分边收割残余
> (决策→ADR · 现状→design · 教训→/learn · TODO→docs/TODO.md)再退役(归档/删,历史在 git)。
> ★本表自动生成(`gen-work-index.py`,勿手编);改 frontmatter 后重跑,CI 守 diff。

<!-- WORK-INDEX:START (auto, gen-work-index.py) -->
| 单元 | 摘要 | 文档状态 | owner / 标记 |
|---|---|---|---|
| [`wi_20261125-resource-experience-unification/`](wi_20261125-resource-experience-unification/) | 统一 Agent、项目、团队、工作的首屏、详情、返回与分批加载；把 Action 做成 Word 式多排动作带（两个作用域、变体下拉、可用性）；统一 Agent 接入地址来源。 | context/spec:🟢 | pm  |
| [`wi_20261126-product-evolution/`](wi_20261126-product-evolution/) | 保留先期研究与47条原始需求；用户后续已授权自主实施，当前执行和验证以计划、实现矩阵及主交接报告为准。 | context/plan:🔵 · context/spec:🔵 · outputs/account-sharing:🟡 · outputs/data-protection-roadmap:🟡 · outputs/operations-and-diff:🟡 · outputs/private-deployment-and-surfaces:🟡 · reports/implementation-matrix:🟣待积分 · reports/report-change-handoff:🔵 · reports/report-handoff:🟣待积分 · reports/report-navigation-ui-handoff:🔵 · reports/report-official-sharing-handoff:🔵 · reports/report-private-cloud-handoff:🔵 · reports/report-review:🟣待积分 | architect  |
<!-- WORK-INDEX:END -->
