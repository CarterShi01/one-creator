---
id: "0157"
title: "空间是一个普通文件夹：可浏览、可导出导入、有变更记录；框架只提供通用目录编码"
status: accepted
date: 2026-11-10
decision: "OC 的核心资产以一个普通文件夹的形态呈现：projects/、team/、work/ 三个顶层目录加 .oc/ 元数据，用户可在「系统 › 文件」浏览，可整包导出、导入（先预览再提交），Project 文件有变更记录与恢复。Team 的文件形态由 contexture-mcp 提供的通用目录编码生成：框架不认识任何 OC 业务概念，只提供把托管图编码成目录、按可改性和相对基准的变化选择节点、把目录覆盖回图并走现有 preview → commit 的能力。导出范围等于可改范围再减去产品默认未改的内容，系统模块的 Role 与 prompt 不导出。"
why: "OC 是中心化、可私有部署的共享上下文空间，自身没有模型能力，它的价值就是数据本身。数据以用户看得懂的目录和文件存在，用户才真正拥有它、不被平台绑定、随时可以不用这个工具。托管图的结构、身份、锁定和事务都在框架里，它的文件形态也应该由框架负责；Project 和 Work 的模型在 OC，它们的文件形态由 OC 负责。"
deciders: [founder, architect]
tags: [space, export, import, history, contexture, files, ownership]
project: "one-creator"
depends_on: ["0144", "0156"]
related_to: ["0145", "0153"]
design_refs: []
supersedes: null
superseded_by: null
---

# 0157. 空间是一个普通文件夹

## 决策

1. 空间文件夹结构：`projects/<slug>/`（含 `project.md`）、`team/`（目录编码）、`work/<task-id>/`、`.oc/`。
2. 框架（contexture-mcp 2.2.0）新增 `contexture.directory/v1`：目录编码、节点选择器、目录覆盖；
   导入复用已有 merge / reconcile 事务，不新增治理旁路。
3. 导出范围 = `mutable` 范围 − 产品默认未改内容；不新增导出字段，规范预留只能收窄的覆盖项。
4. 第一版：`projects/**` 可编辑并有变更记录；`team/**` 只读，可导出导入；`work/**` 只读导出。
5. 版本记录统一体验、两份日志：Team 读图日志，Project 文件用 OC 的文件变更日志，日志本身也是文件。

## 后果

- 好：用户拥有可读、可带走的数据；导入导出与版本记录在框架和应用两层各自闭合。
- 代价：需要新的框架版本、空间 API、文件页与导入预览界面。
- 风险：不导出系统 prompt 不等于保密；运行时它们仍会发给接入的 Agent。
- 详细设计与步骤见 [空间文件夹、Work 一级化与导航重组](../briefs/space-folder-work-and-navigation-design-and-plan.md)。
