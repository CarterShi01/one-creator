# brain-mcp — one-creator 的第一方 MCP 服务层

> 把大脑(Hermes)的能力**以 MCP 工具暴露给 Claude Code 消费**。这是 ADR 0002 "中心移到 CC、
> Hermes 当 MCP 大脑" 的落地起点。**第一方 glue,不进 `external/`**(那是消费的第三方)。
>
> ⚠️ 区分:**本目录 = 我们*暴露*的 MCP 服务**;我们*消费*的第三方 MCP(lark/playwright/
> windows 远程手)配置在 `hermes-home/config.yaml` 的 `mcp_servers:`,与此无关。

## 现状:Slice 1 = kanban(编排脊柱)

交互式 CC 经 MCP 拉 ready 卡 → 执行 → 回写状态/评论/完成/阻塞。看板用的是
**`hermes_cli.kanban_db` 同一个真相源**(webui/dispatcher 也读它),不另起第二个任务库。

**工具面(6 个,全是 Zone 0 数据操作,零模型调用):**
| 工具 | 作用 |
|---|---|
| `kanban_list_ready` | 列 ready 卡(工作队列,可按 assignee 过滤) |
| `kanban_get` | 读单卡详情 + 父卡结果(上游上下文)+ 评论 |
| `kanban_claim` | 原子认领 ready→running(CC 拿所有权) |
| `kanban_comment` | 追加进展/决策评论(审计) |
| `kanban_complete` | 完成 →done + 记 result |
| `kanban_block` | 撞 HITL/不可逆/拿不准 →blocked,交回创始人 |

## 成本纪律(ADR 0002,务必守住)

- 本层**全是数据操作(Zone 0),永不调模型**。推理留在 **② 交互式 CC(flat Max)**;
  未来的 `decompose/route/distill` think 工具会跑在 **① Hermes/LKEAP(便宜、非 Anthropic)**。
- **此服务永不发 `claude -p`(③)**。要给 CC 配的话也用交互式,别让任何 MCP 工具背着你起 headless claude。

## 怎么挂上(host 交互式 CC + 容器内 stdio)

宿主机交互式 CC,经 `docker compose exec` spawn 容器里的服务当 stdio MCP:

```bash
# 在 one-creator 仓根目录(host):
claude mcp add brain-mcp -- docker compose exec -T hermes-agent \
  python /one-creator/brain-mcp/server.py
```
- 容器里 `hermes_cli` 原生可导入、`fastmcp` 已装;`brain-mcp/` 已只读挂进 `/one-creator/brain-mcp`(见 docker-compose.yml)。
- 之后在 CC 里:`列出 ready 卡` / `读 task <id>` / `认领并做这张卡,完成后回写` —— CC 会调上面的工具。

## 验证(离线、确定性、不碰真看板)

```bash
python3 brain-mcp/selftest.py        # 12/12:对隔离临时库跑通 pull→own→progress→finish + block
```
selftest 用 `OC_HERMES_SRC=vendor/hermes-agent` 在沙箱里直接 import 真 `kanban_db`,跑全闭环,不依赖容器、不碰真实看板。

## 路线(后续 slice,均守"图书管理员 not 思考者")

- **slice 2 · memory**:`memory_search/read/write` + notebook 读写(直接读写 plain-md,Zone 0)。
- **slice 3 · think**(① 上)`decompose_goal / route_task`:调 Hermes/LKEAP 拆解/路由,**不走 ③**。
- **slice 4 · roster/skills/governance**:读 `team/*.yaml`、查 7 硬门。

每加一个能力 = 加一个 `*_tools.py`(纯函数 + selftest)+ 在 `server.py` 注册几个 `@mcp.tool`。
