# notebook — 个人知识库(大脑的「磁盘」)

one-creator 的**纯个人笔记**知识库 + 独立项目(repo `CarterShi01/notebook-manager`,由 notebook-manager profile 维护):成长 / 想法感悟、知识沉淀、参考。纯 markdown,人(CEO)主力编辑、手(agent)可读、脑(Hermes)直读用于学习/上浮。
设计依据(管理方式/学习回路/格式标准所站的开源件、思路、方法论)见 [`reference/`](./reference/)。

## 它是什么 / 不是什么
- **是**:你的个人知识库——成长记录、想法感悟、知识沉淀、参考资料。无界、持久、深思熟虑读写。
- **不是**:
  - ① 大脑运行时记忆(那是 `hermes-home/memories` 的 MEMORY.md/USER.md——有界、精选、每轮注入);
  - ② **项目的家**——项目内容只在**项目 repo**(`AGENTS.md` / `docs/adr/` / 代码),协作走 **Kanban**;
  - ③ 各手协作的**上下文中转**(这层身份已退役)。

> ⚠️ **范围已收敛**:早期曾把 项目/角色/event 放这当协作中枢——**已废**。项目只在 repo,notebook 回归纯个人笔记。
> 详见 `docs/notebook-architecture.md` 顶部的作废说明。

> **内存 vs 磁盘**:`memories/` = 大脑内存(小而热、每轮加载,放**指针**);`notebook/` = 磁盘(大而全、按需读)。
> 引用而不吞并(见 `../../team/core/skills/oc-memory-tiering.md`)。**两者已分仓**:大脑记忆在 `one-creator-notebook`,本笔记库是独立项目仓
> `CarterShi01/notebook-manager`(2026-06 从 hermes-home 迁出,见 `docs/notebook-migration.md`),由 notebook-manager profile 维护。

## 目录(分层:素材 → 蒸馏)
```
notebook/
  growth/            成长 / 想法感悟
  imported-notion/   素材库(L0):导入的原始笔记,原样长期保留供蒸馏(见其 README)
  daily/             (可选)按天日志
  knowledge/         蒸馏层(L1):只放学习回路从素材提炼的 insight;保持空,不手动堆
  reference/         本库引用的开源框架/思路/标准(见其 README);非笔记,是"站在谁肩膀上"
  (你的真笔记按自己习惯组织即可)
```
> **分层原则**:`imported-notion/`(及 growth/daily)= **素材/原始层**,原样留着当"米";
> `knowledge/` = **蒸馏层**,只接学习回路(`wiki-fold`)从素材**提升**上来的 insight。
> 升上去的是结论不是原文;原文永远留素材库。详见 `docs/notebook-learning-loop.md`。

## 格式与编辑
- 纯 **CommonMark md + YAML frontmatter + `[[wikilink]]`**;**编辑器无关、文件即真身**,Hermes 直读不依赖编辑器。
- **Mac Obsidian 主力编辑**(双向 git 同步)· **SilverBullet 只读 web 窗口**(`notebook.enjoyapier.cloud`)· 手直读 `/notebook`。
- 同步:Mac Obsidian(Git 插件,SSH)↔ `notebook-manager` 仓 ↔ 服务器(`scripts/notebook-backup.sh`,host SSH)。
  GitHub 当枢纽,三方汇聚;冲突干净 abort 不覆盖。(不再随 hermes-home 备份。)

## 谁怎么用
- **人(CEO)**:在 Obsidian 写你的笔记。
- **脑(未来 `NotebookManager` 角色 + `synthesis` 回路,out-of-band)**:读个人笔记 → 蒸馏 insight 写进 `knowledge/` →
  高价值结论**上浮**到大脑 `MEMORY.md`/`USER.md`。**只做旁路学习,不接管主推理**(详见 `docs/notebook-learning-loop.md`)。
