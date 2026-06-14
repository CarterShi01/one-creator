# brain-mcp — one-creator 的第一方 MCP 服务层

> 把大脑(Hermes)的 **Zone-0 数据操作以 MCP 工具暴露给远程 Claude Code 手消费**。
> 架构真相源 = **ADR 0009/0010(Hermes 为中心)**:Hermes = 嘴+脑+编排环、看板唯一写者;
> 外部手(CC/Codex)= 人触发的异步 subagent,经 MCP **只读拉卡 + 只 report**,不编排、不抢写。
> **第一方 glue,不进 `external/`**(那是我们*消费*的第三方)。
>
> ⚠️ 区分:**本目录 = 我们*暴露*的 MCP 服务**;我们*消费*的第三方 MCP(lark/playwright/
> windows 远程手)配置在 `hermes-home/config.yaml` 的 `mcp_servers:`,与此无关。
>
> ℹ️ brain-mcp **不重写 Hermes**:看板逻辑全部 `from hermes_cli import kanban_db`(与 webui/dispatcher
> 同一模块、同一 SQLite),状态机 / run-id 守卫 / heartbeat 回收 **100% 复用原生**;brain-mcp 只做
> "把原生数据面暴露成远程 MCP + 透传 run-id + OC 分层语义"。原生唯一的 MCP(`mcp_serve.py`)只暴露
> 消息桥、不暴露 kanban/memory/team —— 这就是 brain-mcp 必须存在的理由。

## 现状:kanban(看板/执行)· team(治理/路由)· memory(分层记忆)· notebook(知识召回)

交互式 CC 经 MCP 拉 ready 卡 → 执行 → 回写状态/评论/完成/阻塞;跨界发现走 `report`(outbox)、
撞硬门走 `kanban_block`、远端协作手经 `signal`/`kanban_check` 与本地 bridge 占位进程配合。
**全是 Zone-0 数据操作,零模型调用。**

### kanban —— 看板 / 执行(共用 `hermes_cli.kanban_db` 真相源)
| 工具 | 作用 |
|---|---|
| `kanban_list_ready` | 列 ready 卡(工作队列,可按 assignee 过滤) |
| `kanban_list` | 按状态列卡(ready/blocked/running/done/triage;None=全部) |
| `kanban_boards` | 列所有 board + 当前 board(选/切 board) |
| `kanban_get` | 读单卡详情 + 父卡结果(上游上下文)+ 评论 |
| `kanban_claim` | 原子认领 ready→running,返回 `run_id`(该次执行句柄) |
| `kanban_comment` | 追加进展/决策评论(审计) |
| `kanban_complete` | 完成 →done(带 `expected_run_id`,run-id 守卫原子拒过期写) |
| `kanban_block` | 撞 HITL/不可逆/拿不准 →blocked,交回创始人 |
| `kanban_cancel` | 取消通道·板侧半边:archive 在飞卡、关其 run(配 `kanban_check` 让手自停) |
| `kanban_check` | 取消通道·手侧半边:手按 `run_id` 轮询活性,run 被取消/重排则返回需自停 |
| `signal` | 远端协作手发终态信号(done/blocked)给本地 bridge 占位进程,bridge 据此原生收尾 |
| `awaiting_hand` | 列 running 的 external-bridge 卡 + run_id(供人挑自己要接的活) |
| `kanban_sweep` | housekeeping:回收超时 running(reclaim)+ 依赖就绪 promote todo→ready(逻辑全原生,薄包) |
| `kanban_digest` | 自某事件 id 起的 board 增量摘要(orchestrator 每轮刷新看板用) |

> **run-id 守卫**:claim 拿 `run_id`;complete/check 全程携带 `expected_run_id`;晚到的过期完成被原子拒绝
> → board 永远一致(无重复 done/幽灵写)。这套守卫**逻辑在原生 `kanban_db`**,brain-mcp 只透传。

### team —— 治理 / 路由(OC 自建在 Hermes profile 之上,原生无 team 概念)
| 工具 | 作用 |
|---|---|
| `roster_query` | 谁能干啥(按 role/能力/部门/tier 查 `team/roster.yaml`) |
| `team_manifest` | 发现面投影:roles + 执行器 + tool-hand,一插就看见整个 team |
| `my_work` | 作为执行器(`claude-code`/`codex`/…)拉**属于自己**的 ready 卡(assignee 角色的 `hand`==你) |
| `report` | 跨界自陈(发现/需求)投 outbox,**不自建卡**,等 Hermes 编排决定(ADR 0010 内外环契约) |

> **治理(7 硬门)已整体移除**(2026-06-15,1.0 未跑通前过早,见 docs/oc-system-model-and-control-plane-audit.md):
> 不再有 `governance_check` / `HARD_GATES` / plan_tools 的 sticky-block overlay / dispatcher "prepare-only" 硬门 /
> SOUL 7 门注入。真闸=执行时人在 CC + CC 原生 permission(uniform 覆盖所有卡源头)。
> ⚠️ **当前权限策略 = 全 bypass(`defaultMode: bypassPermissions`,零摩擦)**:安全靠结构性(手无 push/钱/prod 凭证)+
> 人在 CC。引入自治①执行器时再加确定性闸(届时改 install-team.sh 5c 的 PERM + 加 dispatcher gate hook)。

### memory —— 分层记忆(联邦两层,引用不吞并)
| 工具 | 作用 |
|---|---|
| `memory_search` | 跨记忆 grep 召回(全局 + 当前项目),决策/动手前先查 |
| `memory_read` | 读记忆(auto=全局+本项目 / global / project) |
| `memory_write` | 存一条经验,默认 **project** namespace;global→`global-notes.md` |
| `memory_list` | 看记了什么(全局文件 + 各项目 namespace) |
| `memory_ingest_adr` | 把一份 `docs/adr/*.md` 吸收进本项目记忆(摘要),没签出仓库也能召回决策 |

> **绝不自动改 curated `MEMORY.md`/`USER.md`**(人工精选、被 Hermes 注入、有字数预算);工具写入落
> `global-notes.md` 或项目文件。**"上浮"进 MEMORY.md 是刻意的人工/蒸馏步**——"联邦记忆,引用而不吞并"。

### notebook —— 知识召回
| 工具 | 作用 |
|---|---|
| `notebook_search` | grep 知识库,召回蒸馏过的知识/教训(跨项目) |
| `notebook_read` | 读一篇 notebook md(路径限制在 notebook 内) |

## 项目自动 scope(ADR 0004)

brain-mcp 经 MCP `roots/list` 拿 CC 启动目录 → repo 根 → slug,**自动 scope 到当前项目的看板/记忆**,
不串项目。想指定别的项目(或 Codex 这类选名客户端):工具传 `project="名字"` 覆盖。同 repo 的多
git worktree 自动归并到一个项目(共享看板)。**flat 并行 = 你 supervise 的多个交互会话,非无人值守舰队。**

## 成本纪律(务必守住)

- **brain-mcp 全是 Zone-0 数据操作,永不调模型、永不打 Anthropic。** 推理留在 ② 交互式 CC(flat Max)
  与 Hermes 大脑(① LKEAP via `cli-proxy-api` 路由,非 Anthropic、不碰 6-15 计费/封号域)。
- 历史上的 think/plan 编排面(在引擎 ① 上做目标拆解/路由)已随 ADR 0011/0012 重建**整体删除**
  (commit `7739ea7`)——编排回归 Hermes chat,brain-mcp 退回纯数据面。

## 怎么挂上(HTTP 服务 + Tailscale,支持漫游 CC)

brain-mcp 跑成**容器里的 streamable-HTTP 服务**,**只发布在 Ubuntu 的 Tailscale IP**;
**任何位置的 CC**(Mac / 远程 Ubuntu / 本机)经 tailnet 连。漫游 CC 够不到本机文件,所以
**必须服务化**——CC 只调工具拿 JSON,从不读文件。

**1) 起服务**(在 one-creator 仓根,host):
```bash
# .env 里填 OC_TS_IP = 本机 `tailscale ip -4` 的 100.x(留空=仅 127.0.0.1,不外露)
docker compose up -d brain-mcp
docker compose logs --tail=5 brain-mcp        # 看到 FastMCP 在 0.0.0.0:8930 起 = 通
# ⚠️ 改了 server.py / *_tools.py 后必须:docker compose up -d --force-recreate brain-mcp 再重连,
#    否则 live 跑旧镜像、工具面与 repo 漂移。
```

**2) 注册一次(user scope,管所有项目)**(任意 tailnet 设备):
```bash
claude mcp add --scope user brain-mcp --transport http http://<OC_TS_IP>:8930/mcp
claude mcp list                                # ✓ Connected
```
- **鉴权 = tailnet 成员 + ACL**(私网即鉴权,无 token,与 Windows 桥同)。**绝不上公网域名**。

**3) 按项目用(无需启动参数;ADR 0004 项目为核心)**:
```bash
cd ~/work/monge-ai && claude    # 项目自动 = monge-ai(经 roots/list → repo 根 → slug)
```
- 在 CC 里 `列出 ready 卡` / `读 task <id>` —— 自动 scope 到当前项目看板,不串项目。

**本地开发 / selftest 用 stdio**(同机,不必起服务):`OC_MCP_TRANSPORT` 默认 `stdio`,
`server.py` 直接 `python` 跑即可(见下方验证)。

## 验证(离线、确定性、不碰真看板)

```bash
python3 brain-mcp/selftest.py             # kanban — 隔离临时库 pull→own→progress→finish + block + list/boards
python3 brain-mcp/selftest_runid.py       # run-id 守卫 — 过期完成被原子拒
python3 brain-mcp/selftest_bridge.py      # bridge — 占位 heartbeat + 读信号 + 原生收尾
python3 brain-mcp/selftest_worker_context.py  # kanban_get 复用原生 build_worker_context + attachment_get 远程取附件
python3 brain-mcp/selftest_housekeeping.py# housekeeping — reclaim + promote(薄包原生)
python3 brain-mcp/selftest_project.py     # project — 显式>roots(repo根)>error、worktree 归并(假 ctx)
python3 brain-mcp/selftest_memory.py      # memory — read/search/write + 真 ADR ingest + list
python3 brain-mcp/selftest_team.py        # team — roster + manifest + 执行器映射
python3 brain-mcp/selftest_persona.py     # persona — hand 失明门(ADR 0011)
python3 brain-mcp/selftest_multibrain.py  # 多脑 — create→executor-pull→complete(CC/Codex 各拉各的)
python3 brain-mcp/selftest_notebook.py    # notebook — search/read/越界防护(隔离临时库)
python3 brain-mcp/selftest_projector.py   # projector — roster→各执行器 subagent/注册物化
bash team/scripts/project.sh cc           # projector:打印 CC 的 tool-hand 注册(物化)
```
- kanban selftest 用 `OC_HERMES_SRC=vendor/hermes-agent` 直接 import 真 `kanban_db`,跑全闭环,不碰真实看板。
- project/memory selftest 用临时目录/假 ctx —— 全离线、零花费。

## 路线

- ✅ 已落地:kanban · 项目 scope(0004)· memory(分层)· team 治理 + notebook · ADR 吸收 ·
  run-id 守卫 + bridge 占位 + 取消通道(0009/0010)· persona 失明门(0011)· owns 切卡(0012)· projector。
- **后续可选**:
  - **接第二个脑 Codex**:给若干 role 设 `hand: codex`,装 Codex(MCP 客户端连 brain-mcp + 跑
    `project.sh codex`),它经 `my_work(executor='codex')` 拉自己的活。机制已通,差真接 Codex。
  - **notebook 主动蒸馏 / Codex name→slug resolver / CC 自动写 ADR**。

每加一个能力 = 加一个 `*_tools.py`(纯函数 + selftest)+ 在 `server.py` 注册几个 `@mcp.tool`。
