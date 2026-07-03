---
name: write-spec
description: 开一个工作单元并写 spec(要做什么·验收判据):当一张卡预估多 session 或多角色接力时,建 docs/work/<卡号>-<slug>/ 并产出 spec.md(用户故事独立可测 + FR/SC + prd_ref 产品锚)。pm 拥有。写"做什么",不写"怎么实现"(那是 write-plan)。
version: 1.0.0
license: MIT
metadata:
  provenance: {derived_from: spec-kit, via: repo-learn}
  hermes:
    tags: [records, workdocs, spec, pm]
---

# write-spec(工作单元的出生 + 要做什么)

## 何时用
- 卡预估**多 session 或多角色接力** → 必开工作单元(单 session 小卡豁免,用卡内 handoff 即可,ADR 0061 出生阈值);
- 需求变更 → 回来改 spec(单写者 = pm),不在 plan/tasks 里改需求。

## 步骤
1. **查户口(一卡一套,不许第二套)**:看 `docs/work/README.md` 索引 + `ls docs/work/` ——该卡已有单元 → 就地更新它的 spec,不新开。
2. **建单元**:`mkdir docs/work/<卡号>-<slug>` (目录名前缀必须 = frontmatter `card`,validator 警戒);从 records 标准 `templates/work/spec.md` 复制(项目内以 install-records 装载位置为准;OC 仓在 `idp-standards/records/templates/work/`)。
3. **先钉产品锚(`prd_ref`,0061 强制边)**:本次改变服务于 `docs/product/` 哪条?
   - 有 → 填 `prd_ref: ["P-NNNN"]`;
   - 没有但该有 → **先跑 write-prd 立 PRD** 再回来;
   - 确实无从锚(product 根未出生期)→ 显式留空 `prd_ref: []`,认领 validator 的 warn,别编造。
4. **填 frontmatter**:`doc: spec / title / status: draft / owner: pm / card / summary`(合 work-doc.schema;文种必须在 genres.yaml 册上)。
5. **写正文**(照模板):用户故事按 P1/P2 排、**每个独立可测**(只做 P1 也是可用最小增量)、验收 Given/When/Then;FR-NNN 需求 + SC-NNN 可度量成功判据;**范围外**明确写;**不确定的别编造**,标 `[待澄清: …]`。
6. **自检**:`python3 docs/adr/scripts/validate-adr.py docs/adr` + `gen-work-index.py docs/work`(索引 CI 守 diff);创始人/发卡人批 → `status: approved`,卡上带 artifact 指针。

## 纪律
- spec 是**题的工作面投影**:写什么/为谁/怎么算成——**不写技术方案**(plan)、不写任务拆分(tasks)。
- 单写者 = pm:别的角色对 spec 的意见走卡评论/report,不直改。
- 生命周期与积分边纪律见 records-protocol(公共地板)。
