---
description: "在 Agent 内安装、启停、检查或移除 OC Runner"
argument-hint: "[status | install | start | stop | once | logs]"
---

# /runner — 可选 Runner 组件

Runner 是 OC Client 管理的本机执行组件，默认不随 bootstrap 安装，也不得默认启用。用户只在 Agent 内表达
意图，由 Agent 调 `~/.local/bin/oc runner ...` primitive。

- `status` 或空参数：查询安装、enabled、健康、容量与最近错误。
- `install`：先说明会安装本机 owned component、默认 `enabled:false`，确认后安装。
- `start`：从当前 Project binding 与当前 Hand 身份生成 machine-scoped runner id、`hand://` ref、明确的
  `slug=canonical-root`；展示 Project scope、driver 与容量并确认。然后依次调用 Client primitive
  `runner authorize --runner-id … --project …`、Runner primitive `configure --runner-id … --hand-ref …
  --project …` 和 `enable`。授权只覆盖用户 review 的 Project；缺 account session 时转 `/oc repair`。
- `stop`：先展示将停止的本机 Runner，确认后调用 `runner disable`；它先持久化 `enabled:false`，再停止
  service，不能只杀一次进程让 service 自动拉起。
- `once` / `logs`：用于诊断或一次拉取；日志先剔除 credential。

缺 Client 或 credential 时转 `/oc repair`。不要要求用户手工敲 CLI、编辑 systemd/cron 或 export 环境变量。
