---
name: notebook-gardening
description: "笔记库园丁巡检:扫当前 Notebook 项目 worktree 找孤儿笔记/断链/重复/缺标签/该连未连,维护 MOC/索引,出一份园丁报告(只新增报告、绝不改删原笔记)。notebook-gardener 角色用,Hermes 原生自动化。Trigger: 笔记体检 / 园丁巡检 / 整理笔记库 / notebook gardening。"
version: 1.1.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [notebook, pkm, knowledge-base, gardening, maintenance, notebook-manager]
    related_skills: [notebook-synthesis]
---

# 笔记库园丁(notebook-gardening)

> 你巡检的是 **Runner 交给你的当前 Notebook 项目 worktree**(notebook-manager repo;结构:`daily/` `growth/` `knowledge/` `imported-notion/` `.meta/`)。目标:**对抗熵增** —— 让知识库保持可导航、可发现,别烂成只写不读的坟场。
>
> **铁律一:只读全部 + 只新增一份报告。绝不改写/删除/移动任何已有笔记**(那是创始人的资产;园丁只诊断 + 建议,不动手术)。git-backed 也别依赖回滚。
>
> **铁律二:一切路径相对 worktree 根。严禁用绝对 `/notebook` 路径绕过 worktree** —— 那会写到别的活儿的工作区去。也不写 worktree 之外的任何文件、不发送任何外部消息。

## 怎么巡(在 Runner 给的 worktree 根内)
逐项用 terminal/file 扫(命令是真实可跑的,自己按需调整;先 `cd` 到 worktree 根,下面全用相对路径):
1. **孤儿笔记**(没有任何 `[[…]]` 双链指向它、它也不指向别人):
   ```bash
   # 所有 .md 文件
   find . -name "*.md" -not -path "./.*" | sort > /tmp/all_notes.txt
   # 所有被 [[wiki-link]] 引用的目标
   grep -rhoE "\[\[[^]]+\]\]" --include="*.md" . | sort -u > /tmp/linked.txt
   ```
   交叉比对:在 all_notes 里、但既不出现在任何 [[]] 目标、自身又无出链的 = 孤儿。
2. **断链**:`[[X]]` 指向的 X 在库里找不到对应文件 → 断链(列出 source 笔记 + 缺失目标)。
3. **重复/近重复**:标题高度相似、或内容大段雷同的笔记(按文件名 + 首段比对)。
4. **缺标签/未归类**:`daily/` 之外没有 frontmatter tag、或散在根目录没归到 `knowledge/growth/` 的。
5. **陈旧未提升**:`daily/` 里很久的 fleeting 笔记,有内容但从没被提炼进 `knowledge/`(Zettelkasten 的 fleeting→permanent 漏斗堵了)。
6. **该连未连**:主题相近但互不链接的笔记(同关键词/同标签却无 [[]] 互链)→ 建议加双链。

## 产出(只写这一份)
把发现写成一份**新报告**:`.meta/gardener/report-<当天 YYYY-MM-DD>.md`(相对 worktree 根;目录不存在就建)。报告含:
- **摘要**:本次扫了 N 篇,发现 孤儿 x / 断链 y / 重复 z / 缺标签 w / 待提升 v。
- **逐类清单**:每条给 `文件:行` + **证据** + **建议动作**(加哪条 [[link]] / 补什么 tag / 合并谁 / 提升到 knowledge/)。
- **优先级**:断链/孤儿先修(影响可导航性);重复/标签次之。
- 末尾一句:"以上仅建议,改动请创始人(或在 CC 里)执行。"

## 边界
- 【交付物】园丁报告(诊断 + 建议),只新增 `.meta/gardener/`。
- 【不做】改写/删除/移动已有笔记 · 不对外发送 · 不写 worktree 之外的东西 · 不用绝对 `/notebook` 路径。
- **触发方式正交,不在此定义**:本技能只描述"被叫起来时怎么巡、产出什么";谁来叫(手动 chat / 定时 cron / 按需)是独立的触发层,不属于本技能/profile。
