---
description: "在 Agent 内检查、升级、修复或离开本机 OC Client"
argument-hint: "[status | upgrade | repair | leave]"
---

# /oc — OC Client 生命周期

OC Client 管理本机接入、credential reference、checkpoint、outbox 和迁移回执。它不是 Project、Task 或 Session 的事实源，也不运行任务。

- `status`：调用 `~/.local/bin/oc doctor`。
- `upgrade`：说明将更新的 Client/Hand 文件，确认后调用 `~/.local/bin/oc sync`。
- `repair`：先 doctor；未接入则 bootstrap，adapter 漂移则 sync。
- `leave`：先展示 dry-run，明确确认后才执行 `--yes`。

不得输出 token、凭据内容或敏感路径。
