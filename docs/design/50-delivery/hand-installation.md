---
doc: design
title: "Hand 安装、升级与卸载"
status: current
summary: "Claude Code、Codex 和 Hermes 使用同一 live endpoint 和目标原生薄壳；安装是可重复事务，生命周期 hook 只注入项目锚。"
canon_ref: delivery
last_reconciled: "2026-08-26"
owns: [hand-installation]
---

# Hand 安装、升级与卸载

术语索引：[Contexture](../glossary.md#contexture)。

## 1. 安装后形态

每个 [Hand](../glossary.md#hand) 只登记一个带认证的 OC App MCP endpoint。Agent 在运行时通过
Contexture discover/open/invoke 获取能力。目标原生 command 或 plugin 只负责让宿主易于找到入口；
lifecycle hook 只注入 `.oc/project` 等项目锚，不注入业务 Profile、内部拓扑或大段上下文。

## 2. 安装事务

安装先读取 release 和现有 ledger，计算 desired plan，在临时树渲染，验证文件摘要、配置语法和 MCP
registration，再提交并写收据。相同 release 重复安装是幂等操作。目标健康检查失败时不能把半成品
标为 installed。

## 3. 升级与回滚

升级按 release digest 比较差异，仅修改 owned files。提交前保存可恢复状态；新树不健康时恢复原树和
原 ledger。配置 schema 变化由显式 migration adapter 处理，不在 shell hook 中散布一次性判断。

## 4. 卸载

卸载读取 ledger，逐项确认路径仍在目标根内、仍由 OC 认领且内容符合政策，然后删除并清理空的 owned
目录。未知文件或用户改写文件 fail closed，报告冲突交给人处理。

代码锚点：`distribution/apply/package_applier.py:1`、
`distribution/apply/hermes_package_applier.py:1`、`distribution/apply/uninstall.py:1`、
`distribution/lifecycle/claude_code/session-start.sh:1`、`distribution/tests/selftest_uninstall.py:1`。
