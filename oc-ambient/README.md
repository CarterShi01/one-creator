# oc-ambient — ambient 消费层 MCP server

把 [`founder-ambient/`](../founder-ambient/) 的物理世界状态暴露成 **MCP resources**，
让任何 MCP 客户端(CC / Codex / Hermes)`read_resource("amb://…")` 即拿当前状态。

## 为什么独立于 brain-mcp

| | brain-mcp(:8930) | oc-ambient(:8933) |
|---|---|---|
| 面 | 执行(kanban/memory/team) | 感知(person/workspaces/portfolio/situational) |
| 原语 | tools(14 意图) | **resources**(`amb://…`) |
| 刷新 | 热路径同步 | Hermes cron 周期(refresh.py) |
| 消费者 | 手领卡/recall | ambient-officer 规划 / 手读底数 |

正交,故各自端点(brain-mcp 的 `0 改动` 护栏不破:ambient 只读自己 `derived/`，不碰 hermes-home)。

## resources

`amb://person` · `amb://relations` · `amb://workspaces` · `amb://portfolios` · `amb://situational`

无真实数据时返回 `{empty: true, note: …}`(账号/采集未接,结构仍在)。

## 跑 / 注册（与 brain-mcp 同构）

```bash
# 本地 stdio(selftest 用)
python oc-ambient/server.py

# 私域 Streamable HTTP(生产;只发布在 Ubuntu tailnet IP,无公网无 token)
OC_MCP_TRANSPORT=streamable-http OC_MCP_HOST=<OC_TS_IP> OC_MCP_PORT=8933 python oc-ambient/server.py
```

注册给手/脑(同 brain-mcp 模式,Streamable HTTP——Codex 不支持 SSE):
```bash
# CC / Codex
claude mcp add --scope user oc-ambient --transport http http://<OC_TS_IP>:8933/mcp
# Hermes/webui:hermes-home/config.yaml mcp_servers: { oc-ambient: { url: http://<OC_TS_IP>:8933/mcp } }
```

> 🚧 v0:server + resources + selftest 已立;真实数据待 `founder-ambient/scripts/install-sources.sh`
> + 接账号后 `refresh.py` 产出 `derived/`。容器化/常驻(compose 一个 service)= 下一步。
