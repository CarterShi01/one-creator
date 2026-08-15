---
name: write-adr-from-decision
description: 当一次架构/选型/不可逆性质的决策在看板卡上收敛后,用本 skill 把它蒸馏成一份符合 one-creator ADR 标准(轻量 frontmatter + Y-statement,ADR-0023)的决策记录,落进项目 docs/adr/,**若改了系统现状则同 PR 更新对应 docs/design/ 章节并接上双向 provenance**(ADR-0022/0026),回链看板卡,跑校验+刷索引。架构类卡的 DoD = 附一份 ADR。
version: 2.0.0
license: MIT
metadata:
  hermes:
    tags: [decision-records, adr, architecture, governance]
---

# write-adr-from-decision

把"看板卡上各角色现场意见(机器层)"蒸馏成"耐久、可校验、可溯源的 ADR(人读层)"。
标准 = one-creator Project documents 中的 `adr/`(schema:`docs/adr/adr.schema.json`;模板:`docs/adr/adr-template.md`,由 `project/documents/materialize/install-project-documents.sh` 装入项目)。

> **ADR 是按需查的决策档案,不是现状参考(ADR-0023)。** 它记"**当时**为什么这么定";系统**现在**怎么设计的归 `docs/design/`(integral,唯一真相源)。所以:写完 ADR 后,凡这次决策**改变了系统现状**的,必须同 PR 更新对应设计章节(下方步骤 5)——否则 integral 会悄悄过期、或 CI 报 provenance 半链红。

## 何时用(触发线索)
- 卡涉及**架构/选型/接口契约/不可逆或对外**性质,且讨论已**收敛**;
- 你(architect/相关角色)要把结论固化,而不只是留在卡评论里;
- 架构类卡 **完成前必须**产一份 ADR(DoD)。

## 步骤
1. 通过 Brain 读当前 `work_context`/Card + parent + **各角色回执/讨论记录**(= 现场决策意见,deciders 的来源)。
2. 取下一个编号 `NNNN`(看 `docs/adr/` 现有最大号 +1,零填充)。`cp docs/adr/adr-template.md docs/adr/NNNN-<slug>.md`。
3. 填 **frontmatter**(轻量核心:必填只有 `id/title/status/date`;ADR-0023):
   - 必填四项 + 一句话 `decision`(做了什么)+ `why`(一段)。**别为了"完整"硬填一堆**——重 ADR 是反模式。
   - `design_refs: [<章节 stem>]` —— **这次决策改了哪些 `docs/design/` 章节**(如 `["system-model"]`);没改现状就留 `[]`。
   - 需要才填(可选):`deciders`(卡上拍板的角色/founder)、`tags`、`depends_on`/`related_to`(相关 ADR 号)、AgDR provenance(`agent`/`model`/`session`/`kanban`=本卡 task id)。
   - 演化:取代旧决策 → 填 `supersedes` + 把旧 ADR 改 `status: superseded` + `superseded_by`(或一行 `superseded_note`);**永不删旧的**。
4. 填 **正文**(轻量 MADR):**Y-statement 一句话**(在 X 下,面对 Y,决定 Z,放弃 A,达成 B,接受 C)→ **为什么/取舍**(问题 + 考虑过的选项;需要对比就一张小表,别写成论文)→ **后果**(好/坏/代价/后续 + 改了哪些设计章节)。
5. **现状回流(若 `design_refs` 非空 —— 这是 ADR-0022/0026 的命脉,别跳)**:
   - 把这次决策造成的**当前状态变化**写进 `design_refs` 指向的每个 `docs/design/<stem>.md` 章节(就地更新该章节正文 + 刷新它的 `last_reconciled` 日期)。
   - 在该章节 frontmatter 的 `adrs:` 里**加上本 ADR 号**(双向 provenance 回指)。
   - 判据:ADR 写"为什么变",设计章节写"现在是什么"——别把现状留在 ADR 里冒充真相源。
6. **校验+索引**:`python3 docs/adr/scripts/validate-adr.py docs/adr` 通过(它会查 `design_refs↔章节.adrs` 双向链);`python3 docs/adr/scripts/gen-adr-index.py docs/adr` 刷 `docs/adr/README.md`。
7. **回链**:在 Work Unit 支持的 note/report 中写"决议见 ADR-NNNN"；完成时通过 `work_signal(sig="done", result=...)` 引用 ADR 号。若没有持久 WorkItem，只在当前结果中返回链接。

## 纪律
- **一次决策一份 ADR**,扁平编号,角色作 `deciders` 字段(不按角色分目录)。
- **轻量优先**(ADR-0023):必填只有 `id/title/status/date` + 一句话 decision/why;选项表/provenance 字段**需要才填**。
- **accept 一篇带 `design_refs` 的 ADR = 同 PR 更新它指向的设计章节**(步骤 5);CI 守这条双向不变量,漏接即红。
- 项目若用既有目录(如 `docs/decisions/`),沿用该目录;不另起 `docs/adr/`(避免分裂)。
- ADR 是看板卡的交付物;**架构类卡的 DoD = 附一份 ADR**。CI `adr-validate` 校验 frontmatter,是事前自动门。
- 三层别混:**为什么**(审慎决策)→ ADR;**现状**(系统现在如何)→ `docs/design/`;**现场过程** → 看板;跨任务结论才上 profile 记忆。
