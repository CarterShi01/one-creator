---
name: write-spec
description: 为已有 WorkItem 物化共享 Context 并写 context/spec.md(要做什么·验收判据):Project × WorkItem 是最小持久粒度。pm 拥有;写"做什么",不写"怎么实现"。
version: 1.0.0
license: MIT
metadata:
  provenance: {derived_from: spec-kit, via: repo-learn}
  hermes:
    tags: [records, workdocs, spec, pm]
---

# write-spec(工作单元的出生 + 要做什么)

## 何时用
- WorkItem 需要跨 Task/时间/人审共享的业务 Context → 按 manifest `context.sources` 中唯一 required `work-unit` ref 物化目录并写 spec;
- 需求变更 → 回来改 spec(单写者 = pm),不在 plan 或 Backlog Card 里改业务需求。

## 步骤
1. **查 WorkItem**:从 root Card brief/调用参数取得完整 `workitem://<project>/<id>`，再从 manifest `context.sources` 读取唯一 required `work-unit` ref；没有 WorkItem 不得拿 Card 号临时造目录。
2. **建 Context**:正常创建链已幂等创建 `work://<project>/<unit>`；显式修复时运行 `python3 project/workitem/workitem-ops/create_context.py <workitem-ref> <slug>`（使用已激活 `OC_STORAGE_ROOT`），创建 Work Unit 的 `{context,outputs,reports}`，不覆盖已有正文，也不伪造空 Artifact Index。
3. **先钉产品锚(`prd_ref`,0061 强制边)**:本次改变服务于 `docs/product/` 哪条?
   - 有 → 填 `prd_ref: ["P-NNNN"]`;
   - 没有但该有 → **先跑 write-prd 立 PRD** 再回来;
   - 确实无从锚(product 根未出生期)→ 显式留空 `prd_ref: []`,认领 validator 的 warn,别编造。
4. **填 frontmatter**:`doc: spec / title / status: draft / owner: pm / workitem_ref / summary`(合 work-doc.schema;文种必须在册 —— `project/workitem/api.py::document_kinds()`)。
5. **写正文**(照模板):用户故事按 P1/P2 排、**每个独立可测**(只做 P1 也是可用最小增量)、验收 Given/When/Then;FR-NNN 需求 + SC-NNN 可度量成功判据;**范围外**明确写;**不确定的别编造**,标 `[待澄清: …]`。
6. **自检**:`python3 project/workitem/workitem-ops/selftest_workitem_docs.py`；审批后 `status: approved`，root/child Card 只携自足 brief 与 `work://` refs。

## 纪律
- spec 是**题的工作面投影**:写什么/为谁/怎么算成——**不写技术方案**(plan)、不写 Backlog Card/DAG。
- 单写者 = pm:别的角色对 spec 的意见走卡评论/report,不直改。
- 生命周期与积分边纪律见 records-protocol(公共地板)。
