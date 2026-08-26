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
| [`wi_contexture-oc-app-migration/`](wi_contexture-oc-app-migration/) | Contexture oc_app migration ledger | README:🟣待积分 · explicit-facade-cutover-receipt:🟣待积分 | architect one-creator ⚠️ 缺 spec.md |
| [`wi_oc-app-single-facade/`](wi_oc-app-single-facade/) | OC App single-facade final acceptance receipt | final-acceptance-receipt:🟣待积分 · p0-baseline-receipt:🟣待积分 · p1-unified-host-receipt:🟣待积分 · p2-p3-cockpit-account-receipt:🟣待积分 · p4-hermes-agent-runs-receipt:🟣待积分 | architect ⚠️ 缺 spec.md |
| [`wi_oc-app-target-architecture/`](wi_oc-app-target-architecture/) | *(空目录)* | | ⚠️ 无任何文档 |
<!-- WORK-INDEX:END -->
