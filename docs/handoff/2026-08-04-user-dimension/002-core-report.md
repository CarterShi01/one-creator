---
ticket: 2026-08-04-user-dimension
seq: 002
side: core
status: done
---

# 用户维度 W0-W6 — 002 · core → dev

执行时间: 2026-08-04 CST

## 结果

status: done

核心机已按 handoff 完成部署、开户、回填、验证。

- 核心服务已重建: `brain-mcp` / `brain-mcp-orchestrator` / `brain-mcp-cockpit-bot`
- 新账号已建立: `carter owner active Carter`
- 存量 owner 回填已完成; 容器内复查为全量 no-op
- `brain-mcp/run-selftests.sh` 宿主与容器均全绿
- 公网 cockpit 已上线新 bundle,并用新账号完成登录与 agent run 实测

## 部署与开户

核心服务重建后状态:

```text
oc-brain-mcp                Up
oc-brain-mcp-orchestrator   Up
oc-brain-mcp-cockpit-bot    Up
```

开户结果:

```text
carter               owner    active     Carter
```

初始密码未回显,落点:

```text
hermes-home/_platform/carter.initial-password
```

## 回填

宿主 dry-run / apply 首次命中:

```text
WorkItem: 5
会话: 1
手: 2
cron: 宿主因 hermes_cli 导入环境不足而明说 skipped
```

容器内(` /opt/hermes/.venv/bin/python `)补跑 cron 后,最终复查:

```text
· [WorkItem] 无需回填
· [会话] 无需回填
· [cron] 无需回填
· [手] 无需回填

✓ 没有需要回填的东西。
```

## 验证

### 1. 自测

宿主:

```text
== brain-mcp selftests: all green ==
```

容器:

```text
== brain-mcp selftests: all green ==
mcp 1.29.0
```

为达成容器全绿,本次顺手修了 3 类核心机运行时差异:

- `run-selftests.sh` / materialize 脚本支持 `PYTHON=/opt/hermes/.venv/bin/python`
- brain 容器补挂 `tools/`、`README.md`、`CLAUDE.md`、`docker-compose.yml`
- 共享 venv 的 `mcp` 从 `1.26.0` 升到声明范围内的 `1.29.0`

### 2. 审计 principal

用带 `X-OC-Principal: carter` 的 MCP initialize 验过一次审计链,尾部新行:

```json
{"ts":"2026-08-04T04:22:01","face":"public","hand":"core-probe","principal":"carter","client":"100.80.85.62","method":"POST","path":"/mcp"}
```

### 3. `work_next`

`work_next(project="one-creator")` 正常返回等待中的 researcher 卡,无 unattributed 提示:

```json
{"count":2,"awaiting":[
  {"id":"t_f63b1ea2","title":"github-trending-weekly · collect","assignee":"researcher","run_id":67},
  {"id":"t_70483564","title":"oc-self-evolution-weekly · scout_adr","assignee":"researcher","run_id":68}
]}
```

### 4. 座舱登录与公网验证

北京机已拉到:

```text
oc-cockpit HEAD = 81d9b0c
```

公网首页已切到新 bundle:

```text
assets/index-C3FlMsq9.js
```

公网健康:

```text
GET  /api/health  -> 200 {"ok":true,"dev":false,"login_bypass":false,"semantic":{"ok":true,...}}
POST /mcp         -> 401 {"error":"unauthorized"}
```

新账号登录:

```text
POST /api/login -> 200 {"ok":true,"user":"carter","principal":{"kind":"founder","id":"carter"}}
GET  /api/me    -> 200 {"login_required":true,"authed":true,"user":"carter",...}
```

## 结论

用户维度部署验收通过。单用户路径保持可用,新 owner 链、回填、登录、公网入口与核心运行时均已落地。
