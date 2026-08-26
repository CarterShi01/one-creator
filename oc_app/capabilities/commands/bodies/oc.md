---
description: "在 Agent 内检查、升级、修复或离开 OC Client"
argument-hint: "[status | upgrade | repair | leave]"
---

# /oc — OC Client 生命周期

OC Client 是 OC App 在当前 OS account 上的本地 client/collector：它管理 Hand adapter、Runner 等本机程序，
也管理 `~/.oc/client/` 下的 credential reference、checkpoint、outbox、transaction 与 migration receipt。
它不是第二个业务系统，不拥有 Project/Goal/WorkItem 真相。

按 `$ARGUMENTS` 分派；用户无需也不应手工打开 shell：

- `status` 或空参数：Agent 调 `~/.local/bin/oc doctor`，把 Client、OC App、当前 Hand、binding receipt 的
  结果翻译成人话；不展示 token/path 细节。
- `upgrade`：先说明将更新哪些 Client/Hand owned files，确认后调 `~/.local/bin/oc sync`。
- `repair`：先 doctor；若 Client 未完成首次接入，调 `~/.local/bin/oc bootstrap` 并让用户只完成这一次登录；
  若只是 adapter 漂移则调 sync。不得让用户 export Token、配置 PATH 或运行旧 join。
- `leave`：先调 `~/.local/bin/oc leave` 获取 dry-run，展示将移除/保留/备份的内容；明确确认后才加 `--yes`。

所有命令都是 Agent 驱动的本机 primitive。输出中不得泄露 credential；失败时给出 `/oc repair` 内部可执行的
下一步，而不是把内部 CLI 变成新的用户旅程。
