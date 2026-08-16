# OC 自我进化决策报告 · 2026-W24

> 由 `oc-revolution` 角色产出(charter: `team/roles/oc-revolution.md`)。输入=《外部情报报告》intel-2026-W24.md。
> 对照 OC 真相源(CLAUDE.md · ADR 0009/0016/0019/0020 · README 改上游策略)。**纪律:只提案,人决策;落地走正常 ADR+PR。**

## Context(OC 现状缺口,据本周情报对照)

OC 已落地:Hermes 单编排 + board 单写者(ADR 0009/0010)、角色=原生 profile(0016)、workflow.yaml 定义层(0019)、
交互/控制面分离(0020)、ADR-as-code 双向不变式、飞书零 token 通知、自我进化情报环(本环)。
本周情报照出 4 个**真空白**(非措辞、是能力):① 长跑卡无断点恢复/回放;② 路由消歧只靠改描述;
③ 卡片无产物契约(验收标准);④ ADR 体系手填元数据漂移 + 关系不变式只覆盖 supersede。

## 逐信号决策(Considered → Decision)

### D1 · 卡级 checkpoint / 回放(借 LangGraph checkpointer)——【建议:立项评估,中优先】
- **解决的真问题**:OC 长跑卡(workflow DAG 节点、远程手桥代持)崩了只能从头来,无断点恢复、无回放调试。
- **主轴**:✅ 同构(LangGraph supervisor+worker-report = Hermes 单编排+手 report-only;state 集中 = board 单写者)。零冲突。
- **glue-only 能否薄接**:◑ 部分。原生 Hermes kanban 已有 run-id/heartbeat/task_runs;checkpoint 需在卡执行层加"state 快照"——
  **先查原生 hermes-agent 是否已有 checkpoint/恢复设施**(很可能有,11434 commit 的上游),有则零自建只接线,无则评估是否 hermes-patches 薄补。
- **Decision**:**写 ADR 评估**「卡级 checkpoint/回放」,前置=核原生现状(别自造)。不急落地。

### D2 · 路由上下文加权消歧(借 Agent Squad)——【建议:落地,高优先,直击真瓶颈】
- **解决的真问题**:researcher/market-researcher、gtm 集群描述重叠(memory 三处记载的真瓶颈),OC 现只能"改描述"。
- **主轴**:✅ 无冲突(Agent Squad 中心 orchestrator+classifier = Hermes decompose 路由面同构;且已生产验证 OC"description 即路由面"是收敛解)。
- **glue-only**:✅ 薄。OC 路由走原生 kanban_decompose 匹配 profile description;增量=**路由时把近期任务上下文/历史喂进判别**做加权。
  落点=team-ops/routing 的 eval + 原生 decompose 的 prompt 输入(把 board 近期上下文作为消歧信号)。
- **Decision**:**值得落**。先在 team-ops/routing 的混淆矩阵 eval 上验证"加上下文是否降混淆",再决定接进 decompose。这是本周**最高 ROI**。

### D3 · 卡片产物契约 `expected_output`(借 CrewAI)——【建议:落地,与"每卡必带 role"待办合并】
- **解决的真问题**:OC 卡片无验收标准声明;memory 已有待办「每卡必须带 role/校验」。
- **主轴**:✅ 无冲突(纯声明式定义层增量,不碰编排权)。
- **glue-only**:✅ 薄。workflow.yaml 的 task 加可选 `expected_output`(产物契约)字段;workflow.py validate 校验;
  展开时写进卡 body/metadata,CC 手完成时对照。**一并把 role 必填校验加进 workflow.py validate**(现 role 已必填,扩到"卡定义层通用校验")。
- **Decision**:**落地**。workflow.py 加 `expected_output` 字段 + validate;低风险、当 PR 可做。

### D4 · ADR schema 三个轻量增量(借 MADR + structured-madr + ADG)——【建议:落地,低风险一把做】
- **解决的真问题**:OC ADR 元数据手填漂移、关系不变式只覆盖 supersede、缺"决策靠什么确认"。
- **主轴**:✅ 无冲突(纯 as-code schema 增量,正是 OC 范式)。
- **glue-only**:✅ 极薄,改 `adr/schema/adr.schema.json` + `validate-adr.py`:
  - 加 `consulted[]`/`informed[]`(与 AgDR provenance 契合)+ 模板加 **Confirmation 段**(明写"本决策靠哪个 validator/CI 确认")。
  - 加通用 `links[]`(带 `type`: relates-to/depends-on/refines)→ **把双向一致性不变式从 supersede 泛化到 links**(漂移即 CI 红)。
  - 加 `updated` 双日期 + 可选 per-option `risks`。
- **Decision**:**落地**。一个 PR 改 schema+validator+模板;延续 OC「一致性不变式当 CI 门」命脉。

### D5 · git-as-metadata 交叉校验(借 log4brains)——【建议:落地,堵头号痛点】
- **解决的真问题**:OC 头号痛点=声明↔现实漂移;ADR 的 date/deciders 手填易漂。
- **主轴**:✅ 无冲突。
- **glue-only**:✅ 薄。`validate-adr.py`/`gen-adr-index.py` 加一步:用 git log/blame **交叉校验** frontmatter 的 `date`/`deciders`,漂移即告警(不强制覆盖,先告警)。
- **Decision**:**落地**,与 D4 同一 PR。

### D6 · 观望项(记方向,本周不动)
- **MAF middleware → tiered-HITL 硬门工程落点**:理念好但碰 Hermes 编排管线,改动面未知 → 先核原生有无 middleware/hook 点再议。
- **ADG decision-model 可复用库 → 跨项目复利**:战略契合「思维资产可移植」,但是新抽象层 → 想清与现有 adr/ 关系再立项。
- **MetaGPT `rc.watch` 声明式订阅**:现 parents 显式边够用,非急需。
- **structured-madr ADR↔实现自动对账**:自动校验实现符合度难,长期方向。

### D7 · 主动拒绝(反模式确认,写进护栏)
- **manager-agent 自主委派(CrewAI hierarchical)/ Magentic 自主规划(MAF)/ 去中心 pub-sub(MetaGPT)**:
  全把编排权下放 agent 侧 = 第二编排者/多写者,**直接撞 ADR 0009 主轴**。
- **Decision**:**明确拒绝**。本周情报反而**强化**了 OC 主轴的正确性:这些框架的"协作智能"卖点正是 OC 刻意不要的。
  借鉴时铁律=**只取声明式定义层(agents.yaml/expected_output/links/middleware-gate),坚决剥离 agent 自主 delegate。**

## Consequences

**好的**:本周可落地 4 件低风险增量(D2 路由消歧 eval、D3 卡产物契约、D4 ADR schema 扩展、D5 git 交叉校验),
全部 glue-only、零主轴冲突、延续 as-code 不变式命脉;D2 直击真瓶颈是最高 ROI。情报还**证伪了"该引多 agent 框架"的诱惑**——
OC 主轴被 Agent Squad/LangGraph 正向同构、被 manager-agent 模式反向印证。

**代价 / 风险**:D1(checkpoint)前置依赖核原生现状,别自造;D2 需先 eval 证明上下文加权真降混淆再接 decompose(否则是噪声);
观望项(middleware/decision-model)若仓促上=新抽象层维护负担,违背最低维护负担驱动。

## 落地路径(建议优先级)

1. **本周/下周可做**(各一个 PR,glue-only):D4+D5 合并(ADR schema 扩展 + git 交叉校验)→ D3(workflow.py `expected_output`+role 校验)。
2. **需先 eval**:D2(team-ops/routing 加上下文做混淆矩阵实验,降则接 decompose)。
3. **需先核原生**:D1(checkpoint,先查 hermes-agent 上游有无现成设施)。
4. **立项再议**:D6 观望项各写一句 backlog,不仓促。

**纪律复述**:以上全是**提案**;创始人决策后,每条落地走正常 ADR + PR + workflow 流程;能上游 PR 的(如 ADR schema 增量、checkpoint 若需补原生)优先反哺社区,减少 OC 自维护面。

---
*本报告由 oc-revolution 角色据 2026-W24 外部情报产出;真相源对照 CLAUDE.md / ADR 0009·0016·0019·0020。下轮情报 2026-06-15(周一)cron 自动触发。*
