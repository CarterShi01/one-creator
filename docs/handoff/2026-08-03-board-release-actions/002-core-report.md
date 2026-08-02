---
ticket: 2026-08-03-board-release-actions
seq: 002
side: core
status: done
---

# 放行三动作 + 公网面补齐 — 002 · core → dev

执行时间:2026-08-03 01:23 CST

基线 HEAD: `9db4acf`

部署修复提交: `3312f7f fix(core): align workflow runtime deployment`

## 结果

status: done

本单核心验收通过。部署中发现并修复两处核心机运行时差异:

- `hermes-agent` 没有 `OC_HERMES_SRC=/opt/hermes`,导致容器内 contract 测到 repo 同名适配文件而不是 Hermes native `cron` 模块。
- `hermes-agent` 没挂载 `/one-creator/context`,导致 workflow 运行时找不到 `context/api.py`。

之后重建了 `hermes-agent`、`brain-mcp`、`brain-mcp-orchestrator`、`brain-mcp-cockpit-bot`。

## 验收

### ① Hermes contract

```text
✅ kanban_db 契约 25 函数 + 2 patch 符号全在  — 全在
✅ 关键函数参数名匹配契约(rename 即漂移→红)  — 签名稳
✅ 事务冒烟:claim→run-id 守卫→complete 全对  — run_id=7 alive=True guarded=True ok=True done=True
✅ cron.jobs 契约 10 符号全在  — 全在
✅ cron.jobs 关键参数名匹配契约  — 签名稳
✅ cron.scheduler 契约(只依赖公开的 run_job)  — 全在
✅ hermes chat CLI 契约(-q/-Q flag 在;步②/议事依赖)

== 15/15 checks passed ==
✅ Hermes 耦合契约:反腐层单门 + 去脆耦合 + kanban_db 签名/事务 + CLI flag —— 焊牢,bump pin 漂移即红。
```

### ② 面闭集

`selftest_persona.py` 当前为 19 项,不是 brief 写的 18 项。

```text
== 19/19 checks passed ==
== 42/42 checks passed ==
=== surface selftest ===
✓ PASS:worker 失明面(含 learn_deposit/recall、无座舱/写原语)· cockpit 授权面 · 未授权 fail-closed
```

### ③ Workflow HITL 放行流

```text
✅ ★人闸:父 done 后 review 仍 blocked(sticky 不放行)
✅ 创始人 unblock 后 review→ready
✅ WorkItem dependency closure 包含 root + 全部模板 Cards

== 29/29 checks passed ==
✅ OC workflow 定义层(ADR 0019):validate 漂移门 + instantiate DAG + HITL 人闸 sticky 全 sound(offline)。
```

为适配 ADR 0087 的一活一板,同步修了 `workflows/scripts/workflow.py` 和 `selftest_workflow.py`:CLI 传项目板名时允许 WorkItem runtime 自己绑定到 `wi_*` 板,自测后续读写改走实际 `board_ref`。

### ④ 真板冒烟

选了当时存在的 blocked 卡 `t_f63b1ea2 github-trending-weekly · collect`:

```text
{
  "ok": true,
  "status": "ready",
  "promoted": [],
  "note": "已放行 → ready,等 dispatcher 派"
}
after_status: ready
```

后续 dispatcher 已接走,快照里该卡进入 `running`。

### ⑤ team 安装

```text
gen-profiles(v2/ADR 0034): 生成 38 个 profile distribution(其中 25 个 external_bridge) + 38 张 A2A Agent Card → .gen/profiles/<role>/ + .gen/agent-cards/ + .gen/roles.tsv
✓ wrote .gen/roster.v1.json — 39 roles (v1-flat via role_view)
✓ wrote .gen/portal.json — 111 resources ({'skill': 38, 'mcp': 22, 'cc-plugin': 38, 'command': 4, 'hook': 9}) · 39 roles · 2 orphans · 0 no-desc
✅ team 已安装到 hermes-home。
```

安装时有既有可选插件/skillkit 提示,脚本退出码为 0。

### ⑥ 工具面

```text
:8932 cockpit tools = 59
  kanban_unblock=true, kanban_reassign=true, kanban_priority=true
  workitem_create/get/list/accept=true
  cron_status/runs/get/run_output=true

:8933 cockpit-bot tools = 27
  kanban_unblock=true, kanban_reassign=true, kanban_priority=true
  workitem_create/get/list/accept=true
  cron_status/runs/get/run_output=true
```

### ⑦ 快照/health

```text
snapshot selftest: 29 过 · 0 败
health.summary = {"total":43,"red":1,"critical_red":0}
snapshot sources: 18/18 ok
```

唯一红项是非 critical `notebook` 备份陈旧,不阻断本单部署。
