---
ticket: 2026-08-13-runner-automation-followup
seq: 002
side: core
status: in-progress
---

# Runner 自动化生产收尾 — 002 · core → 下一核心机 Session

> 本文件是对 `001-core-report.md` 的一次性续报；推送后不再修改。实现、部署与可控故障矩阵已经
> 收口，但 Claude 官方周额度使最后一条三 Driver 真并发不能诚实标绿，所以本 ticket 暂不写 `done`。

## 更正 001 的当前状态

001 所列 F1-F5 已全部实现并形成生产回执；额外容器级隔离仍按用户裁决排除。现在唯一未完成项是
Claude 订阅额度恢复后重跑 F3_CONCURRENCY。该阻塞不需要代码修改、替换账号或搬运凭证。

## 实际部署的提交

最终文档提交前，主 checkout 与远端均为：

```text
7a621f6b fix(team): query Storage availability through its API
```

本轮 Runner 收尾的主要提交已经位于该提交祖先中：

```text
c059b32b feat(e2e): F1.1 verify lease renewal across production TTL
f2c935ed feat(automation): migrate reflux to governed workflow producer
82907e28 feat(runner): enforce durable per-card tool policies
9b0067a7 test(runner): add full production-axis acceptance suite
e6bb8623 fix(runner): observe gateway runs without orphaning agents
83346c29 fix(automation): expose least-privilege Brain draft tool
1a4c9263 fix(work): project dependency handoffs into runner context
af7038c5 fix(runner): enforce truthful terminal and workspace isolation
faa82aa1 fix(build): consolidate Hermes runner workspace overlay
```

## 结果

| 面 | 生产结果 |
|---|---|
| F1 lease | R5A 在 TTL=2700 秒下持续 3083 秒、renew 10 次并跨首次到期点；R5B 旧 run-id fencing；R5C 正式 Codex Node 重启后沿同 execution 恢复 |
| F2 R4-R8 | HITL 热冷等价路径、poll 兜底、workspace 隔离和 Driver fail-closed 均通过 |
| F3 Hermes | Gateway 长跑、cursor/终态、workspace 绑定通过，断连观察不会遗留孤儿 Agent run |
| F3 三 Driver | 三正式 Node 同时 `active=1`、三个 execution/worktree；精确终止 Codex Worker 后该 lane blocked，Hermes 独立 done；Claude 因官方 429 也诚实 blocked |
| F4 reflux | `oc-reflux-reflect` 已恢复为 active no-agent Workflow producer；同周期幂等，空队列是受控 no-op |
| F5 tool policy | Brain 编译并持久化逐 Card policy；R12 真 Codex read-only 拒写，marker 不存在；三 Driver 的原生映射/degradation 可追溯 |
| F6 生产 | 两个 systemd Runner、Hermes Runner、Gateway、Brain 双面均在线；三个正式 Node 最终 idle/healthy，未终结 execution 已清零 |

完整 Runner 轴回执：

```text
runner-full-20260813-fixed: Total 18 · pass 17 · fail 1 · skip 0
唯一失败: F3_CONCURRENCY
证据: simultaneous=1 statuses=blocked blocked done workspaces=3 markers=0/0/1 idle=1
```

原始有界回执保存在：

```text
/home/claude-user/.oc/e2e-report/runner-axis/runner-full-20260813-fixed/
/home/claude-user/.oc/e2e-report/runner-axis/runner-full-20260813-final/
/home/claude-user/workspace/one-creator/e2e/report/runner-axis/r5a-20260813-020638/results.jsonl
```

## 唯一阻塞

Claude 官方 CLI 在 F3 的真实 execution 中返回：

```text
rate_limit_event
You've hit your weekly limit · resets Aug 16, 7am (Asia/Shanghai)
api_error_status: 429
```

现场没有 `ANTHROPIC_API_KEY` 或第二登录 profile；当前 lane 是用户自己的 first-party Pro 登录态。Runner
已正确把它记录为 blocked，且没有伪造 marker。不得为变绿绕过额度、搬凭证或把 blocked 改写成 done。

额度恢复时间是 **2026-08-16 07:00 Asia/Shanghai**。确认 checkout clean、三个 Node idle 后只重跑：

```bash
cd /home/claude-user/workspace/one-creator
OC_E2E_REPORT_ROOT=/home/claude-user/.oc/e2e-report/runner-axis \
E2E_RUN_ID=runner-f3-after-claude-reset \
bash e2e/runner/f3-concurrency.sh
```

成功判据是 Claude/Hermes 均 done+marker、被精确终止的 Codex lane blocked+无 marker、三个 workspace
互异，最后三个 Node `active=0, health=ok, renew_errors=0`。通过后新增 `003-core-report.md` 并标
`status: done`；不要回改本文件。

## 验证与运行态

```text
brain-mcp/run-selftests.sh                         PASS
team/materialize/model/validate_roster.py          PASS (roles 46, skills 56, mcp 23, resources 127)
workflows/scripts/workflow.py validate --all       PASS (10 workflows; only documented warnings)
Hermes targeted vendor tests                       52 passed, 27 warnings
runner Python compile / E2E Bash syntax / diff      PASS
Cockpit orchestrator + bot health                   ok / ok
Hermes Gateway health                              {"status":"ok","platform":"hermes-agent"}
core-claude-login-01                                online, health=ok, capacity=1, active=0, renew_errors=0
core-codex-login-01                                 online, health=ok, capacity=1, active=0, renew_errors=0
hermes-core-01                                      online, health=ok, capacity=1, active=0, renew_errors=0
```

四条早期探针遗留的 `waiting_human` execution 在收尾时均先由 `work_alive` 证明 lease 已
`alive=false/superseded`，再通过完整 execution identity 与旧 claim token 的 fenced abandon 收敛为
`lost`；三个正式 Node 的 `work_executions` 当前均为 0，没有直接编辑数据库。

## 部署说明

Hermes Gateway 的 workspace 强制绑定已收进
`infra/build/patches/0001-api-server-run-interactions.patch`，Compose 也把 Runner worktree 根挂入 resident
Gateway。完整基础镜像重建只在下载 GitHub s6-overlay 时遇到网络连接中断；不是补丁或测试失败。当前
生产容器使用带同一源码的 `one-creator/hermes-agent:cc`，且 `/opt/hermes` 命名卷已同步相同文件并在
resident 内跑过 52 项测试。后续正常镜像重建会从 tracked patch 重现，不要把运行卷当源码 authority。

## 结论上浮

- `automation-runner.md` §14/§17/§19、Runner E2E 设计、cron placement 与 `docs/TODO.md` 已刷新为
  当前事实；容器级附加隔离不再作为缺口。
- 进程 JSON Driver 只有收到结构化 terminal 才能报成功；CLI 返回码 0 或干净 EOF 不能代替 Agent 终态。
- Gateway run 创建前必须验证并绑定可见的绝对 workspace；terminal 与 file tools 在 terminal 尚未创建时
  也必须解析到该 workspace。
