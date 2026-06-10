# brain-mcp — one-creator 的第一方 MCP 服务层

> 把大脑(Hermes)的能力**以 MCP 工具暴露给 Claude Code 消费**。这是 ADR 0002 "中心移到 CC、
> Hermes 当 MCP 大脑" 的落地起点。**第一方 glue,不进 `external/`**(那是消费的第三方)。
>
> ⚠️ 区分:**本目录 = 我们*暴露*的 MCP 服务**;我们*消费*的第三方 MCP(lark/playwright/
> windows 远程手)配置在 `hermes-home/config.yaml` 的 `mcp_servers:`,与此无关。

## 现状:kanban · think(①)· memory · team(治理)· notebook · 多脑(CC/Codex 同级)—— 按项目自动 scope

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

### Slice 2 = memory(`memory_tools.py`)—— OC **维护你整个上下文**(ADR 0005)

把 OC 的个人记忆层经 MCP 暴露,让任意工具(CC/Codex)读写你的累积经验。**联邦两层**:
**全局**(跟你走:`MEMORY.md`/`USER.md` 人工精选只读 + `global-notes.md` 工具累积)+
**每项目**(跟项目走:`memories/projects/<slug>.md`,经 ADR 0004 按项目 scope)。

**工具面(4 个,Zone 0 纯 plain-md 文件操作,零模型调用):**
| 工具 | 作用 |
|---|---|
| `memory_search` | 跨记忆 grep 召回(全局 + 当前项目),决策/动手前先查 |
| `memory_read` | 读记忆内容(auto=全局+本项目 / global / project) |
| `memory_write` | 存一条经验,默认 **project**(本项目 namespace);global→`global-notes.md` |
| `memory_list` | 看 OC 都记了什么(全局文件 + 各项目 namespace + 当前项目) |
| `memory_ingest_adr` | 把一份 `docs/adr/*.md` 吸收进本项目记忆(摘要),让没签出仓库也能召回决策 |

### Slice 4 = team(`team_tools.py`)+ notebook(`notebook_tools.py`)—— 治理 + 知识召回

**team** = OC 关于"怎么组织/派活/把门"的脑(跟你走);CC 是手,**消费**它(派给谁 / 该不该停),不拥有。
**notebook** = OC 的知识库(plain-md),暴露它 = OC"多源吸收"可被任意工具召回(ADR 0005)。

| 工具 | 作用 |
|---|---|
| `roster_query` | 谁能干啥(23 角色 × 11 部门);按 role/能力/部门/tier 查 |
| `governance_check` | 这动作撞不撞 **7 硬门**(规则粗筛,补充你的判断);撞了 CC 必须 `kanban_block` 问你 |
| `notebook_search` | grep 知识库,召回你蒸馏过的知识/教训(跨项目) |
| `notebook_read` | 读一篇 notebook md(路径限制在 notebook 内) |

### ADR 0007 · 统一 capability + 以 OC 为中心的多脑(CC/Codex 同级)

`team/toolhands.yaml` 是 **tool-hand 端点真相源**;`team/scripts/project.sh <cc\|codex\|brain>` 是
**projector**(一次声明→派生各执行器的 `claude mcp add`/config)。brain-mcp 多脑工具(Zone 0):

| 工具 | 作用 |
|---|---|
| `team_manifest` | **发现面投影**:下游工具一插就看见整个 super-team(roles / 执行器 invoke:agent / tool-hand invoke:tool / 外部 A2A reserved / 治理) |
| `delegate` | 把任务委派给队形:传 `assignee=role` 或留空让 ① 路由;查 7 硬门、落卡(assignee=role,role.hand=哪个执行器拉) |
| `my_work` | 作为执行器(`claude-code`/`codex`/…)拉**属于自己**的 ready 卡(assignee-role.hand==你)。CC 与 Codex 同级,都经 MCP 从共享队列拉活 |

> **多脑机理**:卡的 assignee 是 role,role 的 `hand` = 执行器(未设→默认活跃引擎 claude-code;显式 `codex`→Codex)。
> CC `delegate` → OC `route_task` 选执行器 → 落共享 kanban → 各执行器 `my_work` 拉自己的活、`kanban_complete` 回写。
> **A2A 只给你不控制的外部自治 agent(`external_agents`,reserved)**;自有 Codex 走 MCP-pull(更强)。
> `think_route_task` 读真 roster 路由、返回 `executor`;`governance_check` 是粗筛安全网,真门仍以 HITL 为准。
> team/notebook/toolhands 经 compose 只读挂进容器。

> **绝不自动改 curated `MEMORY.md`/`USER.md`**(它们是人工精选、被注入、有字数预算);工具写入
> 落 `global-notes.md` 或项目文件。**"上浮"进 MEMORY.md 是刻意的人工/蒸馏步**——"联邦记忆,引用而不吞并"。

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
python3 brain-mcp/selftest.py          # 17/17:kanban — 隔离临时库 pull→own→progress→finish + block + list/boards
python3 brain-mcp/selftest_think.py    # 21/21:think — 注入假 LLM,验装配/JSON容错/HITL门/引擎①背板
python3 brain-mcp/selftest_project.py  # 11/11:project — 显式>roots(repo根)>error、worktree 归并(假 ctx)
python3 brain-mcp/selftest_memory.py   # 17/17:memory — read/search/write + 真 ADR ingest + list
python3 brain-mcp/selftest_team.py       # 19/19:team — roster + 7 硬门 + manifest + 执行器映射(ADR0007)
python3 brain-mcp/selftest_multibrain.py # 9/9:多脑 — create→executor-pull→complete + CC/Codex 各拉各的
python3 brain-mcp/selftest_notebook.py   # 5/5:notebook — search/read/越界防护(隔离临时库)
python3 brain-mcp/selftest_plan.py       # 26/26:plan — 杠杆环两入口 prepare-only
bash team/scripts/project.sh cc          # projector:打印 CC 的 tool-hand 注册(ADR0007 物化)
```
- kanban selftest 用 `OC_HERMES_SRC=vendor/hermes-agent` 直接 import 真 `kanban_db`,跑全闭环,不碰真实看板。
- think selftest 把引擎 ① **注入成假函数**;project/memory selftest 用临时目录/假 ctx —— 全离线、零花费。

**真连 ① 冒烟(在容器内,会真花一点 LKEAP 计量,不碰 Anthropic):**
```bash
docker compose exec -T hermes-agent python3 -c \
 "import sys; sys.path.insert(0,'/one-creator/brain-mcp'); import think_tools as T; \
  print(T.decompose_goal('给 notebook 加全文搜索并上线'))"
```

## 路线(后续 slice)

- ✅ 全部已落地:~~kanban~~ · ~~think(①)~~ · ~~项目 scope(0004)~~ · ~~memory(slice 2)~~ · ~~team 治理 + notebook(slice 4)~~ · ~~ADR 吸收~~ · ~~杠杆环 plan(0006)~~ · ~~统一 capability + 多脑 CC/Codex 同级 + projector(0007)~~。
- **后续可选**:
  - **接第二个脑 Codex**:给若干 role 设 `hand: codex`,装 Codex(MCP 客户端连 brain-mcp + 跑 `project.sh codex`),它经 `my_work(executor='codex')` 拉自己的活。机制已通,差真接 Codex。
  - **A2A(外部不可控 agent)**:`toolhands.yaml` 的 `external_agents` 留位;真接外部自带 A2A 端点的 agent 时再实现 client/server。
  - **notebook 主动蒸馏 / Codex name→slug resolver / CC 自动写 ADR**(同前)。

每加一个能力 = 加一个 `*_tools.py`(纯函数 + selftest)+ 在 `server.py` 注册几个 `@mcp.tool`。
