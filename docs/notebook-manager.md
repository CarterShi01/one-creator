---
doc: reference
title: "Notebook Manager（历史 tombstone）"
status: current
summary: "旧 Notebook Manager Project/profile 的历史说明；活契约已迁入 Notebook Authority"
last_reconciled: "2026-08-14"
---

# Notebook Manager（历史 tombstone）

Notebook 曾被建模成独立 Project，并使用专属 profile、Board 与项目级能力。该模型已经退役：
`project://notebook-manager` 只保留不可逆的 archived 声明，供历史 ref 解析，不再进入活跃项目闭集、
导航、Area/Goal 项目映射、Board 或新 WorkItem 路由。

当前活契约在 [Notebook Authority](../oc_app/modules/notebook/README.md)：

- Authority 声明与公开边界：`oc_app/modules/notebook/`；
- Vault 必须由 `OC_NOTEBOOK_DIR` 显式配置，仓库源码目录不是内容 fallback；
- 正文通过 `notebook://{path}` 按需读取，快照只带 metadata；
- 捕获统一走 `notebook_capture` mutation；
- `notebook-gardener`、`notebook-synthesizer`、`notebook-editor` 是 `project: "*"` 的全局
  Notebook 能力，不再绑定历史 Project；
- Storage、备份/恢复、调度、外部编辑器与 Team routing 各自归自己的 Authority/运维面。

历史 profile、迁移脚本或 ADR 中出现 “Notebook Manager” 仅用于解释旧部署，不能作为新实现依据。
