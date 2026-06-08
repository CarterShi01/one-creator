---
name: write-adr-from-decision
description: 当一次架构/选型/不可逆性质的决策在看板卡上收敛后,用本 skill 把它蒸馏成一份符合 one-creator ADR 标准(MADR + AgDR frontmatter)的决策记录,落进项目 docs/adr/(或项目既有 decisions 目录),回链看板卡,跑校验+刷索引。架构类卡的 DoD = 附一份 ADR。
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [decision-records, adr, architecture, governance]
---

# write-adr-from-decision

把"看板卡上各角色现场意见(机器层)"蒸馏成"耐久、可校验、可溯源的 ADR(人读层)"。
标准 = one-creator `adr/`(schema:`docs/adr/adr.schema.json`;模板:`docs/adr/adr-template.md`,由 `install-adr.sh` 装入项目)。

## 何时用(触发线索)
- 卡涉及**架构/选型/接口契约/不可逆或对外**性质,且讨论已**收敛**;
- 你(architect/相关角色)要把结论固化,而不只是留在卡评论里;
- 架构类卡 **完成前必须**产一份 ADR(DoD)。

## 步骤
1. `kanban_show()` 读卡 + parent + **各角色评论**(= 现场决策意见,deciders/consulted 的来源)。
2. 取下一个编号 `NNNN`(看 `docs/adr/` 现有最大号 +1,零填充)。`cp docs/adr/adr-template.md docs/adr/NNNN-<slug>.md`。
3. 填 **frontmatter**(必填 + AgDR provenance):
   - `id/title/status/date/deciders`(deciders=卡上拍板的角色/founder;consulted/informed 按评论补)。
   - **AgDR**:`agent`=你的角色(如 architect)、`model`=当前模型、`session`/`kanban`=本卡 task id、`trigger`=触发事件。
   - 演化:取代旧决策则填 `supersedes` + 把旧 ADR `status: superseded` / `superseded_by`(永不删旧的)。
   - 图边:`depends_on`/`related_to` 填相关 ADR 号。
4. 填 **正文**(MADR):Y-statement 一句话 → Context/Problem → Decision Drivers → **Considered Options 表**(显式对比+风险)→ Decision Outcome(选谁+理由)→ Consequences(好/代价/后续)。
5. **校验+索引**:`python3 docs/adr/scripts/validate-adr.py docs/adr` 通过;`python3 docs/adr/scripts/gen-adr-index.py docs/adr` 刷 `docs/adr/README.md`。
6. **回链**:在看板卡评论写"决议见 ADR-NNNN";`kanban_complete` 的 summary 引用 ADR 号。

## 纪律
- **一次决策一份 ADR**,扁平编号,角色作 `deciders` 字段(不按角色分目录)。
- 项目若用既有目录(如 `docs/decisions/`),沿用该目录;不另起 `docs/adr/`(避免分裂)。
- ADR 是看板卡的交付物;**merge 人工门会检查 ADR 在不在**(见 one-creator `docs/hitl-governance.md`)。CI `adr-validate` 校验 frontmatter,是事前自动门。
- 决策**为什么**写这,**现场过程**留看板,**跨任务结论**才上 profile 记忆——三层别混。
