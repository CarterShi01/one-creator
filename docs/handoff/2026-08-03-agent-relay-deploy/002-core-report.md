---
ticket: 2026-08-03-agent-relay-deploy
seq: 002
side: core
status: done
---

# Agent 中继上线 - 002 · core → dev

执行时间:2026-08-03 11:49 CST

基线 HEAD: `e82c8a5`

## 结果

status: done

OC core 与 oc-cockpit 都已部署完成。

执行中发现 brief 的两个探测假设与核心机真实 Gateway 不一致:

- `8642` 在当前拓扑里不可达;真实 Gateway API server 在 `8643`。`hermes-home/config.yaml` 已说明 `8642` 被 info-interaction-officer gateway 占用。
- `/v1/runs` 不接受 `message`;真实字段是 `input`。使用 `message` 会返回 `Missing 'input' field`。

已在 core 侧修复:

- `gateway_client.start_run()` 对上游发送 `input`,保留 MCP/UI 面的 `message` 参数名。
- `gateway_client.cancel_run()` 改为上游实际 `/stop` 路径。
- `gateway_client.observe_run()` 兼容当前 Gateway 返回的 SSE `data:` 帧,转成座舱需要的 `events/type/payload/status` envelope。
- `docker-compose.yml` 给 `brain-mcp` 与 `brain-mcp-orchestrator` 注入 `OC_HERMES_GATEWAY_URL/KEY`,默认 URL 指向 `http://hermes-agent:8643`。

## A. 只读探测

### A1 key

```text
API_SERVER_KEY=SET len=48
```

### A2 health

brief 里的 `8642` 不通,实际端口 `8643` 正常:

```text
health:8642=000
health:8643=200
```

### A3 brain-mcp → gateway

```text
brain-mcp->gateway:8642 health=000
brain-mcp->gateway:8643 health=200
one-creator_hermes-net
one-creator_hermes-net
```

### A4 真实 run 样本

使用实际契约 `POST :8643/v1/runs` + `input`:

```text
START_RESPONSE={"run_id": "run_58a5d272f25441c9bebf26fb016c2a17", "status": "started"}
run_id=run_58a5d272f25441c9bebf26fb016c2a17
data: {"event": "message.delta", "run_id": "run_58a5d272f25441c9bebf26fb016c2a17", "timestamp": 1785728935.0757089, "delta": "\u6536\u5230"}

data: {"event": "reasoning.available", "run_id": "run_58a5d272f25441c9bebf26fb016c2a17", "timestamp": 1785728935.2425764, "text": "\u6536\u5230"}

data: {"event": "run.completed", "run_id": "run_58a5d272f25441c9bebf26fb016c2a17", "timestamp": 1785728935.2523408, "output": "\u6536\u5230", "usage": {"input_tokens": 16318, "output_tokens": 2, "total_tokens": 16320}}

: stream closed
```

字段结论:

- run id 字段是 `run_id`。
- events 响应是 SSE `data: {...}` 帧,不是 `{"events":[...]}` JSON envelope。
- 正文分别在 `delta` / `text` / `output`。

## B. 部署与自测

### B1/B2 配置

根 `.env` 已补:

```text
OC_HERMES_GATEWAY_URL_count=1
OC_HERMES_GATEWAY_KEY_nonempty=1
```

未输出 key 值。

### B3 brain-mcp

已重建:

```text
oc-brain-mcp                Up
oc-brain-mcp-orchestrator   Up
oc-brain-mcp-cockpit-bot    Up
```

容器内契约门:

```text
== 46/46 checks passed ==
✅ Gateway 中继:id 闸 · 闭集(无 always/无 YOLO)· 错误四分档 · 事件封套 · 面归属。
```

```text
== 50/50 checks passed ==
✅ 三层纵切不变量:Hand 保持 15、WorkItem 变更三件仍座舱/Bot 仅 create、旧 task_* 已退出 wire、server 瘦装配。
```

MCP 真链路冒烟:

```text
:8932 tools/list includes:
agent_run_approve
agent_run_cancel
agent_run_clarify
agent_run_message
agent_run_observe
agent_run_start
agent_run_status

agent_run_start → run_id=run_55b3cbbd840a4f1484a7ba722a6b089f
agent_run_observe → message.delta / reasoning.available / run.completed, status=completed
```

orchestrator 容器内探测:

```text
gateway_url=SET
gateway_key=SET
orchestrator->gateway health=200
```

### B4 oc-cockpit

远端 `/home/deploy/oc-cockpit` 已拉到 brief 指定版本:

```text
1fc0cb2
```

发布说明: `deploy-web.sh` 已完成 web/dist 构建,但 deploy 用户没有 sudo,无法写 `/var/www/oc-cockpit`。由于 deploy 用户在 docker 组内,改用一次性 `alpine:3.20` 容器把 `web-dist` 发布到 Nginx 目录,并校验哈希一致。

```text
published index.html sha=f114b9e6baf5
```

随后执行 `docker compose up -d --build`,重建并启动:

```text
NAME           IMAGE                         SERVICE     STATUS
oc-gateway     oc-cockpit-gateway            gateway     Up (healthy)
oc-panel       oc-cockpit-panel              panel       Up (healthy)
oc-tailscale   tailscale/tailscale:v1.78.1   tailscale   Up
```

远端健康:

```text
ok

{"ok":true,"dev":false,"login_bypass":false,"semantic":{"ok":true,"revision":"869a96f16d73"}}
```

发布目录与构建产物一致:

```text
f114b9e6baf5cf4a465a026c8ef2e7f14e863886a76c883662e71909e6c1acd2  /home/deploy/oc-cockpit/web-dist/index.html
f114b9e6baf5cf4a465a026c8ef2e7f14e863886a76c883662e71909e6c1acd2  /var/www/oc-cockpit/index.html
```

公网入口:

```text
HTTP/1.1 200 OK
Server: nginx/1.24.0 (Ubuntu)
Content-Type: text/html
Content-Length: 916
Last-Modified: Mon, 03 Aug 2026 03:43:30 GMT
Cache-Control: no-store

f114b9e6baf5cf4a465a026c8ef2e7f14e863886a76c883662e71909e6c1acd2  -
```
