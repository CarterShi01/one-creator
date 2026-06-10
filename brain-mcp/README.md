# brain-mcp — one-creator 的第一方 MCP 服务层

> 把大脑(Hermes)的能力**以 MCP 工具暴露给 Claude Code 消费**。这是 ADR 0002 "中心移到 CC、
> Hermes 当 MCP 大脑" 的落地起点。**第一方 glue,不进 `external/`**(那是消费的第三方)。
>
> ⚠️ 区分:**本目录 = 我们*暴露*的 MCP 服务**;我们*消费*的第三方 MCP(lark/playwright/
> windows 远程手)配置在 `hermes-home/config.yaml` 的 `mcp_servers:`,与此无关。

## 现状:Slice 1 = kanban(编排脊柱) · Slice 3 = think(在 ① 上动脑)

交互式 CC 经 MCP 拉 ready 卡 → 执行 → 回写状态/评论/完成/阻塞。看板用的是
**`hermes_cli.kanban_db` 同一个真相源**(webui/dispatcher 也读它),不另起第二个任务库。

**工具面(8 个,全是 Zone 0 数据操作,零模型调用):**
| 工具 | 作用 |
|---|---|
| `kanban_list_ready` | 列 ready 卡(工作队列,可按 assignee 过滤) |
| `kanban_list` | 按状态列卡(ready/blocked/running/done/triage;None=全部)—— 看 blocked/在途用它 |
| `kanban_boards` | 列所有 board + 当前 board(选/切 board) |
| `kanban_get` | 读单卡详情 + 父卡结果(上游上下文)+ 评论 |
| `kanban_claim` | 原子认领 ready→running(CC 拿所有权) |
| `kanban_comment` | 追加进展/决策评论(审计) |
| `kanban_complete` | 完成 →done + 记 result |
| `kanban_block` | 撞 HITL/不可逆/拿不准 →blocked,交回创始人 |

### Slice 3 = think(`think_tools.py`)—— brain-mcp **第一次真动脑**

让**便宜的大脑(①)前置思考**:你不在时把目标拆成 ready 卡、给任务定角色/引擎,
等你带交互式 CC(②)入环时是拉"已嚼好"的卡,而不是从零想。**推理跑在引擎 ①
(LKEAP via `cli-proxy-api` 路由),非 Anthropic、不碰 6-15 计费/封号域。**

**工具面(2 个,纯推理,只调 ①,写零数据):**
| 工具 | 作用 |
|---|---|
| `think_decompose_goal` | 把高层目标拆成有序、依赖清晰的子任务(seq/role/depends_on/**hitl_gate**/acceptance)。**只返回计划,不建卡** —— 把结果交给上面的 `kanban_*` 落卡 |
| `think_route_task` | 给任务定 角色 + 执行引擎(①想/②做/③避免)+ 标 HITL 硬门 |

> **纯推理、不写库**:think 工具产出"计划/决策",落卡是另一步(Zone 0 的 `kanban_*`),
> 刻意分开,让"动脑(①)"和"数据操作(Zone 0)"不混。

## 成本纪律(ADR 0002,务必守住)

- **kanban 层全是数据操作(Zone 0),永不调模型**;**think 层只调引擎 ①**(LKEAP,便宜、非 Anthropic)。
  执行推理留在 **② 交互式 CC(flat Max)**。
- **此服务永不发 `claude -p`(③),也永不打 Anthropic。** think 工具内置硬背板
  `_guard_engine_one`:base_url 指向 Anthropic、或 model 以 `claude` 开头,直接拒绝。
- 引擎 ① 接法(默认即容器内值,可用 env 覆盖):`OC_BRAIN_LLM_BASE_URL=http://cli-proxy-api:8317`、
  `OC_BRAIN_LLM_MODEL=tc-code`、`OC_BRAIN_LLM_API_KEY=local-router-key`(计量 key,非订阅 OAuth)。

## 怎么挂上(HTTP 服务 + Tailscale,支持漫游 CC)

brain-mcp 跑成**容器里的 streamable-HTTP 服务**,**只发布在 Ubuntu 的 Tailscale IP**;
**任何位置的 CC**(Mac / 远程 Ubuntu / 本机)经 tailnet 连。漫游 CC 够不到本机文件,所以
**必须服务化**——CC 只调工具拿 JSON,从不读文件。

**1) 起服务**(在 one-creator 仓根,host):
```bash
# .env 里填 OC_TS_IP = 本机 `tailscale ip -4` 的 100.x(留空=仅 127.0.0.1,不外露)
docker compose up -d brain-mcp
docker compose logs --tail=5 brain-mcp        # 看到 FastMCP 在 0.0.0.0:8930 起 = 通
```

**2) 注册一次(user scope,管所有项目)**(任意 tailnet 设备,Mac/远程/本机皆可):
```bash
claude mcp add --scope user brain-mcp --transport http http://<OC_TS_IP>:8930/mcp
claude mcp list                                # ✓ Connected
```
- **鉴权 = tailnet 成员 + ACL**(私网即鉴权,无 token,与 Windows 桥同)。**绝不上公网域名**(ADR 0002/0003)。

**3) 按项目用(无需启动参数;ADR 0004 项目为核心)**:
```bash
cd ~/work/monge-ai && claude    # 项目自动 = monge-ai(brain-mcp 经 roots/list 拿 CC 启动目录 → repo 根 → slug)
```
- 在 CC 里 `列出 ready 卡` / `读 task <id>` —— **自动 scope 到当前项目的看板**,不串项目。
- 想指定别的项目(或 Codex 这类选名客户端):工具传 `project="名字"` 覆盖。
- **并行**:每项目 / 每 git worktree 起一个 `claude`,全连**同一个** brain-mcp,**每会话经 per-session roots 各自 scope**;同 repo 的多 worktree 自动归并到一个项目(共享看板)。**flat 并行 = 你 supervise 的多个交互会话,非无人值守舰队(ADR 0002 红线)。**

**本地开发 / selftest 用 stdio**(同机,不必起服务):`OC_MCP_TRANSPORT` 默认 `stdio`。

**本地开发 / selftest 用 stdio**(同机,不必起服务):`OC_MCP_TRANSPORT` 默认 `stdio`,
`server.py` 直接 `python` 跑即可(见下方验证)。

## 验证(离线、确定性、不碰真看板)

```bash
python3 brain-mcp/selftest.py        # 12/12:kanban — 对隔离临时库跑通 pull→own→progress→finish + block
python3 brain-mcp/selftest_think.py  # 21/21:think — 注入假 LLM,验提示装配/JSON容错/HITL门/引擎①背板/错误处理(离线、零花费)
```
- kanban selftest 用 `OC_HERMES_SRC=vendor/hermes-agent` 直接 import 真 `kanban_db`,跑全闭环,不碰真实看板。
- think selftest 把引擎 ① 调用**注入成假函数**,纯 stdlib、不联网、不花钱 —— 验的是接线/解析/规则,不是 LLM 质量。

**真连 ① 冒烟(在容器内,会真花一点 LKEAP 计量,不碰 Anthropic):**
```bash
docker compose exec -T hermes-agent python3 -c \
 "import sys; sys.path.insert(0,'/one-creator/brain-mcp'); import think_tools as T; \
  print(T.decompose_goal('给 notebook 加全文搜索并上线'))"
```

## 路线(后续 slice,均守"图书管理员 not 思考者")

- **slice 2 · memory**:`memory_search/read/write` + notebook 读写(直接读写 plain-md,Zone 0)。
- ~~**slice 3 · think**(① 上)`decompose_goal / route_task`~~ ✅ **已落地**(`think_tools.py` + `selftest_think.py`)。
- **slice 4 · roster/skills/governance**:读 `team/*.yaml`、查 7 硬门(route 可据真 roster 路由)。

每加一个能力 = 加一个 `*_tools.py`(纯函数 + selftest)+ 在 `server.py` 注册几个 `@mcp.tool`。
