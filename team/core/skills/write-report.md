---
name: write-report
description: 给工作单元写 report-<kind>.md(qa 测试/评审/交接):结论先行、范围与诚实边界、严重度发现表(每条带证据)、移交段。qa/code-reviewer 拥有;对别人文档的意见走 report,不直改对方文档(单写者纪律)。
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [records, workdocs, report, qa, review, handoff]
---

# write-report(评审 / 测试 / 交接)

## 何时用
- 验成功判据/Artifact(qa)、独立评审(code-reviewer)、记录需跨 Card/时间复用的结论 → 每次一份 `work://<project>/<unit>/reports/<role>/report-<kind>.md`；同 kind 复验就地更新自己那份。

## 步骤
1. **建档**:从 records 标准 `templates/work/report.md` 复制到 `reports/<role>/report-<kind>.md`;frontmatter `doc: report / owner: <你的角色> / workitem_ref / report_kind`。
2. **§0 结论先行**:判定(通过/有条件通过/不通过)+ 两三句话——读者只看这段就该知道结果。
3. **§1 范围与方法 + 诚实边界**:验了什么、怎么验(命令/维度)、**没覆盖什么**;对照 WorkItem 成功判据、Card 期望输出和候选 Artifact refs。
4. **§2 发现表**:按严重度排(阻塞/高/中/低),每条 = 位置(file:line 或文档锚)+ 一句话缺陷 + **证据**(复现步骤/输出摘录)。没证据的发现不上表。
5. **§4 移交段**(handoff 必填):下一棒需要知道的状态/未完事项/坑;**值得上浮的教训标出来**——退役时经积分边收割(→ /learn 或 design)。
6. **§5 附验证输出**:关键命令原样输出,**失败也照贴**(如实报,不粉饰)。
7. **自检**:`python3 project/workitem/workitem-ops/selftest_workitem_docs.py`。

## 纪律
- report 是**你 own 的声音**:对 spec/plan/Artifact 的意见写在这里,不直改对方文档(单写者,records-protocol §4)。
- 测运行行为/评质量,**不替人改实现**(角色边界照 roster description)。
- 生命周期/积分边见 records-protocol。
