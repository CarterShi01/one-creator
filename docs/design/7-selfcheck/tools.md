---
doc: design
title: "Tools — 开发期闸、生成与一次性迁移"
status: current
canon_ref: selfcheck
owns: [tools]
summary: "仓根 tools/ 只属于开发生命周期：架构/验证闸、确定性生成发布和有删除条件的一次性迁移；任何生产 Host、Worker、业务规则或权威写路径都不能依赖它。"
last_reconciled: "2026-08-25"
---

# Tools

术语：[Cockpit](../glossary.md#cockpit) · [Distribution](../glossary.md#distribution) ·
[Hand](../glossary.md#hand) · [Runner](../glossary.md#runner) · [Storage](../glossary.md#storage)

## 它解决什么问题

`tools/` 容易变成逃避分层的杂物间。这里把它限定为开发期入口：生产运行图不能 import 或执行仓根
tools；需要被 service、cron、Compose 或 lifecycle 调用的逻辑必须进入产品层。

| 类 | 例子 | 生命周期 |
|---|---|---|
| 架构/验证闸 | `tools/architecture/`、`tools/verification/` | 与被守规则同寿 |
| 确定性生成/发布 | capability manifest、Infra/Architecture view 编译器 | 与声明/目标合同同寿 |
| 一次性迁移 | `tools/migration/` | 达到删除条件并完成验证后删除 |

生产归属：常驻协议在 `oc_app/hosts/service`，人工入口在 `oc_app/hosts/cli`，后台任务在
`oc_app/hosts/workers`，业务规则和外部状态在 `oc_app/modules/*`，跨业务技术底座在
`oc_app/platform`，Hand 生命周期资源在 `distribution/lifecycle`。

依赖方向可以是 tools 调产品公开/组合 API；产品代码、Cockpit、Runner、Storage、Distribution 与 Ops
反向依赖 tools 一律判红。`tools/architecture/check_oc_app_architecture.py:229` 同时扫描 Python import
和生产 shell/yaml 命令，拒绝 `tools.*`、`python tools/...` 与 `/one-creator/tools/...`。

```bash
python3 tools/architecture/check_oc_app_architecture.py
python3 tools/verification/check_agent_interface_dependencies.py
python3 tools/check_comment_hygiene.py origin/<base-branch>
```

实现锚点：`tools/architecture/check_oc_app_architecture.py:229`、
`tools/verification/check_agent_interface_dependencies.py:1`、
`tools/verification/agent_interface_gate.py:15`、`tools/check_comment_hygiene.py:1`。
