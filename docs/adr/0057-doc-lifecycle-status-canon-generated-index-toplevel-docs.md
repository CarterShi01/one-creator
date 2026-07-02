---
id: "0057"
title: "文档生命周期:status 受控字段 + canon 唯一仲裁 + 索引生成化 + 顶层 docs 纳管(runbook 升一等 kind;ADR 子系统零改动)"
status: accepted
date: 2026-07-03
decision: "给 records 体系补上『死』的机制,治『只生不死』:①design/顶层文档 frontmatter 加受控 status(draft|current|done|superseded)+ summary,目录×status 合法矩阵入 CI(design/ 只许 draft|current,done/superseded 出现即红=同 PR 删或搬 research/);②docs/design/README 章节索引改生成(gen-design-index,照抄 gen-adr-index 模式,CI diff 守护)——『不在索引里』这个状态物理消失;③canon/canon_ref frontmatter + validator 唯一性不变式:每个抽象域恰好一篇 status:current 的 canonical,『单一真相源』从 prose 宣称变机检注册;④顶层 docs/ 纳管:runbook/reference 升一等 doc kind(runbook=会再执行的操作程序,一次性执行记录不算),validator 作用域扩到全 docs/,一次性调查/评估/旧计划出清到 research/ 或删;⑤research 归档铁律补丁:归档前收割活 TODO 进 docs/TODO.md,正文含待办标记即 warn;⑥write-design-doc skill 加『先查户口』步:动笔前查 canon 注册表,同域已有 canonical 默认外科手术改写,新开篇必须显式声明 canon/canon_ref/supersedes 关系。ADR 子系统(56 篇、schema、gen-adr-index、banner)零改动——创始人拍板维持现状。"
why: "2026-07-03 全面审计实证:文档系统 per-file 纪律满分(frontmatter 47/47、research banner 10/10、last_reconciled 逐文件真实)但系统级回收为零——docs/design/ git 历史上从未删除过任何文件;47 篇里 21 篇在手维护的 README 索引之外(含被两章钦定为 canonical 的 team-meta-model=孤儿真相源);同一 team/resource 抽象域上 6+ 个『单一真相源』prose 宣称无仲裁;5 篇已完成的执行计划(17-19 个✅)仍住 design/;顶层 51 篇里 ~25 篇一次性调查/评估/旧计划无任何生命周期标记,与 13 篇真 runbook 混住拉低整层可信度。根因是结构性的:agent 时代写作成本趋零而治理成本不变、会话边界变成文档边界、收敛不在任何关键路径上、唯一防线 check_doc_drift 只防『引用死人』不防『两个活人都自称 canonical』。多不是病(ADR 56 篇有生成索引+banner+append-only 契约=图书馆),不死才是病(顶层无契约=堆积房)。"
design_refs: ["idp-standards-layer"]
deciders: [founder, architect]
consulted: [dev]
informed: [pm, qa]
tags: [architecture, docs, records, lifecycle, canon, index-generation, runbook, idp-standards, glue-only]
project: "one-creator"
agent: claude-code
model: claude-fable-5
session: "2026-07-03 OC 架构审查建议2 → 文档机制 tier-0 审计(规则/执行/实践三层)→ 创始人拍板重设计"
trigger: "创始人定文档为 tier-0 基础设施,要求审查现行写文档机制并重设计;ADR 维持现状不动"
supersedes: null
superseded_by: null
depends_on: ["0022", "0023", "0026", "0027", "0028", "0030", "0049"]
related_to: ["0036", "0056"]
kanban: ""
---

# 0057. 文档生命周期(status + canon + 生成索引 + 顶层纳管)

> **一句话(Y-statement)**:在"records 体系宪法完整(0022→0049)、per-file 纪律满分、但系统级回收为零
> (design/ 历史零删除、21/47 脱册、6+ 真相源宣称无仲裁、顶层 25 篇一次性产物无标记)"的背景下,
> 面对"靠自觉大扫除 / 一次性清理不改机制 / 机制化"三条路,我们决定**机制化**:status 受控生命周期 +
> canon 唯一仲裁 + 索引生成化 + 顶层 docs 纳管(runbook/reference 升一等 kind),全部是既有机制的推广
> (status 抄 ADR、索引生成抄 gen-adr-index、不变式抄 consistency-invariants-as-CI、kind 扩展抄 0026-0028);
> 放弃"靠自觉"(实证零执行)与"只清一次"(三个月后复发),
> 以达成**『不在索引里』物理消失、『谁是真相』可机检、『做完的计划』无法永生、顶层不再是法外之地**,
> 接受**一次性清仓劳务(可拆卡派手)+ 每域 canonical 需创始人摊牌拍板 + frontmatter 多三个受控字段**的代价。
> **硬边界:ADR 子系统零改动**(创始人拍板);notebook 层不在本决策范围。

## 为什么 / 取舍

**问题结构**(2026-07-03 三层审计,证据见 design 章节 §10):写的一侧已被 0022-0049 治理到很高水平,
死的一侧完全缺失——没有 status(死活不可机读)、没有生成索引(在册/脱册靠人肉)、没有 canon 仲裁
(真相源靠 prose 自称)、没有退役 DoD(0 删除的实证)。

| 选项 | 为什么不 |
|---|---|
| A(选中)机制化:status+canon+生成索引+顶层纳管 | — |
| B 靠自觉(补文档写作纪律) | 实证已否:learning-loop 执行计划里写了"做完一步删一步",执行为零;一人公司无编辑角色,自觉无外部压力 |
| C 一次性大扫除不改机制 | 生产端被 agent 加速、回收端无机制 → 清完三个月复发;审计本身就是第二次发现同样问题 |
| D 连 ADR 一起改(写前三问门) | 创始人拍板:ADR 维持现状。append-only 档案数量不是病,留待日后 |
| E 文档全面生成化(从代码/声明生成 design) | design 是人策展的现状积分(0022 定调),生成的只该是**元数据**(索引/banner),不是内容 |

**机制细节的单一真相源 = `docs/design/idp-standards-layer.md` §10**(本 ADR 只记决策与取舍)。要点:

1. **status**:`draft|current|done|superseded` 受控枚举 + `summary` 一句话(供索引生成)。
   目录×status 合法矩阵:design/ 只许 draft|current(done/superseded 即红,同 PR 删或搬 research/);
   顶层只许 current;research/ 语义恒为 archived(banner 已管)。
2. **生成索引**:`gen-design-index.py`(AUTO 标记区块,人写导语保留)+ 顶层 `docs/README.md` 生成
   (runbook/reference 分组)。CI `git diff --exit-code` 守护,与 ADR 索引完全同套路。
3. **canon**:每个抽象域恰好一篇 `canon: <domain>` 且 status:current;同域其余必须 `canon_ref` 指向它。
   正文"单一真相源"字样不再承重(含此字样但无 canon 字段 → warn)。
4. **顶层纳管**:`doc: runbook`(会再执行的操作程序;一次性执行记录不算 runbook,是 log → research/)
   与 `doc: reference`(活参考,机器化现有人肉 banner)。validator 作用域扩到全 docs/。
5. **research TODO 收割**:0027 铁律补丁——归档前除收割结论外必须收割活 TODO 进 docs/TODO.md。
6. **出生控制**:write-design-doc skill 第一步查 canon 注册表(=生成索引),同域已有 → 默认改写;
   新开篇必须显式声明关系。治"会话边界=文档边界"的根因。

## 后果

- **好**:索引永不滞后且"脱册"不可能;真相源唯一性可机检(新文档想自立门户在 CI 撞墙);
  执行计划完成即退役成为原子动作;顶层从堆积房变图书馆(51→~25 篇,全部有 kind 有契约);
  agent 读文档的"猜哪份是真的"税清零。
- **代价**:一次性清仓劳务(P3,可拆卡);canon 摊牌需创始人对每个域拍板(P2 待拍板清单在执行计划);
  schema/validator 双份(idp-standards/records 标准侧 + docs/adr 运行时侧)需同步改——本就是 0049 的
  既定分发模型,非新增负担。
- **顺带修正**:idp-standards-layer.md §8 残留的"待立 ADR 0044"过时行(实际已落为 0049)就地更新。
- 实施排序与验收:曾有 `docs/design/doc-lifecycle-execution-plan.md`(P1 机制 / P2 canon 摊牌 / P3 清仓);
  该计划已按本 ADR 自己的规矩执行完毕并**退役删除**(done 计划不留 design/,历史在 git)——它是新机制下第一篇被正规退役的执行计划。

## Verification

- 机制:validator 对 status 矩阵/canon 唯一性/顶层 frontmatter 的每条规则各有红例与绿例(selftest);
  gen-design-index 重跑幂等,CI diff 门生效。
- 状态:P3 完成后——design/ 全在册且索引=事实;每域恰好一 canonical;顶层每篇有 kind;
  design/ 出现第一次 git 删除(历史性时刻);research/ 无活 TODO。
- 行为:下一篇由 agent 写的设计文档,动笔前经"查户口"步,产出要么是外科手术改写、要么带显式关系声明。
