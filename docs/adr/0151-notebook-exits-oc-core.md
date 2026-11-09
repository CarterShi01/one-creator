---
id: "0151"
title: "Notebook 整体退出 OC Core"
status: accepted
date: 2026-11-09
decision: "OC Core 不再包含 Notebook：Notebook 模块与 Markdown/Git Vault 适配器、MCP notebook Role 与 8 个 Tool、/v1/notebook HTTP 路由、Cockpit 笔记页与全部“记录到笔记”动作、SilverBullet 部署、Vault 备份 cron、Notebook 灾备 recipe、OC_NOTEBOOK_DIR 和 Notebook 的消息生产者全部删除，不保留独立目录或兼容路径。库中仍处于 open 的 Notebook 消息由追加迁移 message.v2 撤回。个人笔记工具（例如 Obsidian）完全在 OC 之外。"
why: "OC 的长期材料只有 Project Resource 一套权威（ADR 0150 之后 Notebook 是唯一残留的第二套正文权威），而 Notebook 依赖宿主机上的外部 Git Vault、SilverBullet 与 cron，原生运行时与两种部署形态都不携带它。与 ADR 0149 对 Hermes 的处理一致：Core 不保留供应商或个人工具专属的装配点。"
design_refs: [modules, interfaces, data, operations, cockpit]
deciders: [founder, architect]
tags: [notebook, core-boundary, simplification, cockpit, mcp]
project: "one-creator"
depends_on: ["0149", "0150"]
related_to: ["0090", "0135"]
supersedes: ["0135"]
superseded_by: null
---

# 0151. Notebook 整体退出 OC Core

## 决策

Notebook 不再是 OC 的业务域。删除而不是迁出：没有新的 `notebook/` 顶层目录，Git 历史是唯一的找回途径。

| 范围 | 处置 |
| --- | --- |
| `oc_app/modules/notebook`、`oc_app/capabilities/notebook` | 删除；Runtime 根不再有 `notebook` Role（78 Role / 65 Skill / 328 Tool） |
| `/v1/notebook/{list,read,captures}` | 删除 |
| Cockpit 笔记页、`notebook.capture` / `notebook.deposit` 动作 | 删除；旧 `v=notebook`、`v=memory&knowledge=notebook` 链接落到首页 |
| SilverBullet、Vault 备份 cron、`notebook-dr` recipe、`OC_NOTEBOOK_DIR` | 删除；cron 协调器仍会从旧主机上清掉 `notebook-backup.sh` 与 `message_conditions` 行 |
| `notebook.inbox.backlog` 消息 | 类型删除；追加迁移 `message.v2` 把仍为 open 的此类消息撤回（`withdraw_reason=producer-retired`），历史不改 |
| 架构图 knowledge-context | 只说明 Project Resource；SilverBullet 结构事实删除 |

Hermes 包里的 Notebook 实例（`hermes/instances/notebook`、`notebook-editor` Profile）随之下线：Hermes mock 由五角色变为四角色（Conversation、Cron、Information、Team）。

## 后果

- Vault 内容不在 OC 数据里，删除代码不会删除任何用户笔记；旧主机上 `OC_NOTEBOOK_DIR` 指向的目录由 owner 自行处置。
- 负向门禁（`dedicated_identifiers`、bundle signatures、External Agent exit 检查）保留 notebook 相关条目，防止重新耦合。
- 历史文档、ADR 0090/0135 与 `docs/archive/notebook-vault/` 保留为历史记录。
