---
id: "0030"
title: "README ↔ 设计文档 治理:README=局部操作面(reference+how-to+指针)/ design=系统解释;单一真相 + 顶部指针约定 + 指针完整性校验"
status: accepted
date: 2026-06-18
decision: "厘清散落各目录的 README 与 docs/design/ 的分工:README = 该目录的【局部操作面】(它是什么/怎么用/怎么开发 + 指针),design = 【系统级解释】(架构怎么样/为什么,按关注点,唯一真相源)。规则:一个事实只活一处,README 不复述架构真相、改持指针。立薄约定:子系统 README 顶部带一行架构指针 + 机读标记 `<!-- design-ref: <stem> -->`;validate-adr.py 校验该指针指向的设计章节存在(opt-in,指针不悬空)。不合并两者(Diátaxis:不同象限不同读者),只去重叠。"
why: "README 由【位置】定义(进某目录第一眼读的),design 由【内容类型+受众】定义(系统架构当前状态)——两条正交轴。把二者当同一物候选去问『留哪个』是错问;真正的病是同一架构真相在 README 和 design 各写一份→漂移(team/README ↔ design/team-roster 的『三层对齐』即活例)。业界(Diátaxis 分象限 + docs-as-code 邻近原则 + arc42 专设架构文档 + DRY-for-docs)一致:两类都留、按需分工、单一真相、下层指向上层不拷贝。本 ADR 把这条从惯例升为 adr/ 记录标准的一部分(声明→install→校验)。"
design_refs: ["README"]
deciders: [founder, architect]
tags: [docs, design-system, single-source-of-truth, readme, diataxis, glue-only]
depends_on: ["0022", "0026"]
related_to: ["0023", "0027", "0028"]
agent: architect
model: claude-opus-4-8
session: "2026-06-18 README↔design 去重叠 + 治理标准化"
---

# 0030. README ↔ 设计文档 治理(局部操作面 vs 系统解释 + 单一真相 + 指针校验)

> **一句话(Y-statement)**:在散落各目录的 README 与 `docs/design/` 边界模糊、同一架构真相被两边各写一份而漂移(`team/README` ↔ `design/team-roster` 的『三层对齐』)的背景下,面对"该合并成一个、还是各管各"的问题,我们决定**按 Diátaxis 给二者分工**(README=局部 reference+how-to+指针 / design=系统解释)、**一个事实只活一处**、并立**顶部指针约定 + 指针完整性校验**,放弃"合并成一处"(丢邻近原则)和"放任双源"(必漂移),以达成现状真相不被各处 README 污染,接受"README 写架构真相时要自律下沉到 design"的成本。

## 为什么 / 取舍

**README 是『槽位』(由位置定义),design 是『层』(由内容类型+受众定义)——两条正交轴。** 所以"只留一个"是错问:你不会因为有了系统架构图就撕掉每个零件的标签。要回答的是"每个槽放哪层内容"。

- **README**(每目录)= **局部操作面**:这个目录/组件**是什么**、**怎么跑/开发**、里面**有啥**;读者是"正在动这个目录的人"。Diátaxis 的 reference + how-to,邻近代码故易保鲜。
- **design/`<concern>`** = **系统级解释**:整个系统**怎么设计/为什么这个形状**,按关注点组织,唯一架构真相源(ADR-0022)。Diátaxis 的 explanation;arc42/C4 的"专设架构文档"。

**病**:同一架构真相在两边各写一份 → 改一处忘一处、读者不知信谁。活例:`team/README` 与 `design/team-roster` 都写"三层 L1–L3 对齐",`design` 甚至写"详表见 README"——真相被劈成两半。

**业界怎么处理(都不主张合并,主张分工+单一真相):**
| 框架 | 主张 | 落到本仓 |
|---|---|---|
| **Diátaxis**(Django/Cloudflare/Gatsby) | 文档分 tutorial/how-to/**reference**/**explanation**,混写是头号失败 | README≈reference+how-to(局部);design≈explanation(系统) |
| **arc42 / C4** | 专设系统级架构文档,独立于代码旁局部 doc | = `docs/design/` |
| **docs-as-code / 邻近原则** | 文档贴近代码才保鲜 → 留每目录 README | 保留各 README |
| **DRY-for-docs**(知识只表达一次) | 一个事实活一处,别处引用(transclude/link) | **本 ADR 的杠杆:README 持指针不持拷贝** |

| 选项 | 优点 | 缺点 |
|---|---|---|
| **A(选中)分工 + 单一真相 + 指针约定 + 校验** | 既保 README 邻近保鲜、又保 design 单一真相;机器查指针不悬空 | README 作者要自律(架构真相下沉 design) |
| B 合并成一处(只留 design 或只留 README) | 无重复 | 丢另一侧价值(邻近 or 系统视图);不同读者被迫读错粒度的文 |
| C 放任双源(现状) | 零改动 | 必漂移(已发生) |

## 落地(声明 → install → 校验,与 adr/ 同范式)

- **约定(薄)**:有对应设计章节的子系统 README,顶部放一行架构指针 + 机读标记:
  ```
  > 🧭 架构/现状以设计文档为准:docs/design/<chapter>.md。本 README = 该子系统操作面。
  <!-- design-ref: <stem> -->
  ```
  README 只留 identity + 用法 + 目录内容;架构真相一律下沉 design、此处引用。design 章节**不写** how-to(那是 README 的活)。
- **校验(teeth,declaration→instance)**:`validate-adr.py` 扫 repo 内 README(排除 vendor/.gen/reference),**带 `<!-- design-ref: <stem> -->` 标记者,其指向的 `docs/design/<stem>.md` 必须存在**,否则红。**opt-in**(不强制每个 README 都有标记)——主要挡"设计章节改名/删除致 README 指针悬空"。这是 README 侧的 `design_refs↔adrs` 不变量同款。
- **install**:`install-records.sh` 已带 validator;约定写进 `adr/README.md` + `docs/design/README.md`。
- **首例**:`team/README.md` 的"概念对齐"整段(三层 + 逐框架表 + hand 第四维 + 复用红利)收进 `docs/design/1-citizens/team.md §三层概念`,README 改一行指针 + 标记。

## 影响

- 现状真相源 `docs/design/` 不再被各处 README 复述污染;README 回归"上匝道 + 操作面"。
- 新增机器不变量:README 的架构指针不悬空(章节改名即红)。
- 仅 opt-in,不强制全仓 README 立刻加标记——增量采纳。
- **已知第二处重叠(本 ADR 未动,留待逐对处理)**:`team/README.md` 目录树 ↔ `design/team-roster.md` 维度一模块树,二者手工 sync(design 内已有 sync 注记)——是个刻意选择,后续按本 ADR 判据逐对收敛(目录树偏 README 的 reference 职,design 维度一可改持指针)。
- CI:`design_refs:["README"]` ⟷ `docs/design/README.md` frontmatter `adrs` 回指(ADR-0022 不变量)。

> 注:这是**决策档案**,不是现状参考。README↔design 治理**现在**怎么用看 `adr/README.md` 与 `docs/design/README.md`;本文过期会被加历史 banner。
