# 工作面索引(docs/work/)

> 工作面 = 「一次改变的状态」(流量;知识面 = 系统的状态,在 ../design 等)。
> 单元键 = 看板卡:`docs/work/<卡号>-<slug>/{spec,plan,tasks,report-*}.md`(ADR 0061)。
> 生命周期 draft→approved→in-progress→done→integrated;done 后经积分边收割残余
> (决策→ADR · 现状→design · 教训→/learn · TODO→docs/TODO.md)再退役(归档/删,历史在 git)。
> ★本表自动生成(`gen-work-index.py`,勿手编);改 frontmatter 后重跑,CI 守 diff。

<!-- WORK-INDEX:START (auto, gen-work-index.py) -->
| 单元 | 摘要 | 文档状态 | owner / 标记 |
|---|---|---|---|
| [`design-docs-restructure/`](design-docs-restructure/) | 治 0057 未覆盖的存量病:活文档之间内容重叠 + 与代码漂移;审计→拍板→逐域手术三步,一域一 PR | plan:🟢 · report-audit:🔵 · spec:🔵 · tasks:🔵 | architect  |
<!-- WORK-INDEX:END -->
