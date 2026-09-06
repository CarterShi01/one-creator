---
id: "0137"
title: "Project 多文种按 policy 单写到中央私有 Desk 或 Project Git"
status: accepted
date: 2026-09-07
decision: "Project 为六个固定文种分别声明 Desk 或 project-git；默认 Desk，任一文种只允许一个写 authority。"
why: "非 Git 项目也需要透明、可查、可备份的长期文档，而代码相关设计应能留在原生仓库；显式单写避免中央镜像与项目 Git 产生冲突。"
design_refs: [10-application/context, 20-modules/knowledge, 60-data/storage, 60-data/authorities, 30-interfaces/cockpit]
deciders: [founder, architect]
related_to: ["0113"]
---

# 0137. Project 多文种按 policy 单写到中央私有 Desk 或 Project Git

> **一句话**：面对有 Git、无 Git和跨机器 Project，我们决定由 Project 对 product/design/adr/research/
> runbook/reference 分别选择中央私有 Desk 或已确认 workspace 的 Git 路径，放弃双写和中央仓库镜像。

## 为什么 / 取舍

Desk 只是 OC 管理的一棵中央私有文件夹，不是任意文件系统浏览器。它的 durable Git 足以作为无 Git 项目的
透明后备；选择 project-git 时，Agent 直接操作 `docs/<genre>`，OC 只解析目标，不复制正文。

代价是切换 location 不是瞬间同步动作：需要显式迁移内容并解决冲突；workspace 不可用时 Git 文种会诚实
显示不可访问。

## 后果

- Project 保存 revisioned `document_policy`；新 Project 默认六文种写 Desk。
- Desk 当前 founder-only 且不含共享语义；共享区另列 TODO。
- 旧 `project.docs` 暂时只读兼容，新写入永远遵循 policy 的单一目标。
