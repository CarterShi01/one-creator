# brain-mcp — one-creator 的第一方 MCP 服务层

> 🧭 模块架构见 [`docs/design/brain-mcp-architecture.md`](../docs/design/brain-mcp-architecture.md);
> authority 边界与能力面见 [`docs/design/control-plane.md`](../docs/design/control-plane.md)。**本文只讲怎么用。**
<!-- design-ref: brain-mcp-architecture -->

> 把大脑(Hermes)的 **Zone-0 数据操作以 MCP 工具暴露给远程 Claude Code / Codex 手消费**。
> brain-mcp 是第一方 glue:Hermes 仍是 Card/DAG/Run 的本地执行 authority,OC 只暴露能力面、
> 做边界校验、持久化业务结构、聚合投影并透传 run-id。
>
> ⚠️ 区分:**本目录 = 我们暴露的 MCP 服务**;我们消费的第三方 MCP(lark/playwright/
> windows 远程手)配置在 `hermes-home/config.yaml` 的 `mcp_servers:`,与此无关。

## 目录结构

顶层按**域**组织。导入策略仍是 **`_paths.py` 把所有子目录加进 `sys.path`**:
存量模块名不变,所以 `import work_api` 不随移动改写。`server.py` 与 selftest 入口先 `import _paths`。

```
brain-mcp/
├── server.py            MCP 装配器:按 principal×role 能力面注册工具
├── _paths.py            导入引导:把所有子目录加进 sys.path(包内扁平导入)
├── _repo.py             伸到 brain-mcp **之外**取东西(infra/ · team/ · project/ · goal/),惰性且允许失败
├── app/                 组装与聚合:server wiring · HTTP routes · snapshot · semantic 编译
│   ├── http/            GET /cockpit/snapshot · /cockpit/health · /admission · /oc/bundle
│   ├── adapters/        人面 snapshot 的只读适配器
│   └── semantic/        handbook/inventory 派生物与校验
├── kernel/              共享内核:principal/persona/surface/admission/egress/ingress/audit · oc.db · refs
│   └── boundary/        所有边界纪律;`.state/` 是机器本地状态,不进库
├── domains/             承重域:每个域拥有自己的不变量和 store/adapter
│   ├── work/            WorkItem 业务状态、归属、租约、执行入口
│   ├── execution/       Hermes kanban / run / plan 反腐层
│   ├── memory/          中心 Memory 空间与 Basic Memory port
│   ├── context/         Context ref 与正文读取
│   ├── project/ team/ goal/ infra/
│   ├── record/ notebook/ schedule/ agent/
│   └── identity/ usage/
├── usecases/            跨域写编排:open/plan/accept/abandon/pull/report/respond/deposit/harvest/declare/onboard
├── offline/             不在 MCP 请求路径上:dispatch · sourcing · housekeeping
└── tests/               全部 selftest_*(跨层 layering/contract 在此根)
```

> **两个面,两种分辨率**:
> MCP 工具给 agent,persona-aware、失明、一次一类、私域全量字段;
> `app/snapshot.py` 给人,多源聚合、经 `kernel/boundary/egress.py` 裁剪、一屏可决。
> `app/http/` 只是传输入口,零业务逻辑。

## 现状:三层纵切 = 23 个公共意图 + cockpit 原语(docs/design/interaction-alignment.md §9)

L2 = 按能力**纵切 4 类**,只暴露**意图**工具;写/家务**原语**下沉 cockpit。**全是 Zone-0 数据操作,零模型调用。**
**条件注册**(`server.py` 按能力清单):
- **thin 手 `:8930`(persona=hand)** = 注册 **20 个 scoped 意图**(work_* / learn_deposit /
  recall_* / team 只读 / Task core+executor)。动态正文聚合 `context_read`、写原语、team 写/编排连出现都不出现 →
  ADR 0011 失明在 wire 上成立。
- **座舱 `:8932`(persona=orchestrator)** = 上面 + **team_*** 规划 + **cockpit_api** 原语/家务 +
  **records_api** 回执索引。

> **ADR 0034 Phase 3**:注册真相源从 `persona.is_orchestrator()` env 二分**升级为 `surface.surface_for(principal, role)` 能力清单**(`brain-mcp/kernel/boundary/surface.py`,principal scope + fail-closed)。**向后兼容**:只设旧 `OC_MCP_PERSONA` 时派生 role(orchestrator→cockpit / hand→worker),现有 :8930/:8932 两实例部署一行不用改。完整 role-in-URL(单进程按连接发不同面)待 FastMCP 多挂载。

> 原则:**写/动作经 L1 命令(`/work`/`/team`);只读 `recall_*` 可直调**。每个意图薄包装 L3 适配层
> (`from hermes_cli import kanban_db`,与 webui/dispatcher 同真相源),**绝不重写 Hermes、绝不在 *_api import hermes_cli**。

### EXECUTE — `work_*`(领卡→执行→回写,hand+座舱)
| 意图 | 作用(= 旧工具) |
|---|---|
| `work_next` | 领活:列 running 的 bridge 代持卡 + run_id(供人接)(= awaiting_hand) |
| `work_context` | 读单卡完整原生上下文 + 附件清单;`fetch=<file>` 取附件内容(= kanban_get + attachment_get) |
| `work_signal` | 发终态信号 done/blocked/failed 给 bridge,bridge 据此**原生** complete/block(= signal;手不直接改卡) |
| `work_alive` | 取消通道·手侧:按 run_id 轮询活性,被取消则自停(= kanban_check) |
| `work_report` | 跨界自陈(discovery/need 等)投 outbox,不自建卡(= report,ADR 0010 内外环) |

### LEARN — `learn_deposit`(hand+座舱)
| 意图 | 作用 |
|---|---|
| `learn_deposit` | 默认把高价值学习回流进**可移植**项目记忆 + 排周回放;显式 destination 可写 project-doc/resource 等资料层 |

### RECALL — `recall_*`(只读,可直调,hand+座舱)
| 意图 | 作用 |
|---|---|
| `recall_memory` | 搜/读/列个人记忆(global + 本项目);`query=`搜 · `list=`列(= memory_search/read/list,只读) |
| `recall_notebook` | 搜/读知识 notebook;`query=`搜 · `path=`读(= notebook_search/read) |
| `recall_board` | **persona-aware**:手 `view=mine` 只本人卡(= my_work);座舱 `view=list/boards/digest` 全板(= kanban_list/boards/digest)。整板视图非 orchestrator 即 denied(守 ADR 0011 失明) |
| `context_read` | **Cockpit-only**。按 `memory://` / `runlog://` / `repo://` / `artifact://<workitem-id>/<artifact-id>` 读取授权正文；Artifact 经 WorkItem Store + Index 定位。Panel 委派接收者范围，核心与 Project exposure 求交并按整轮 byte budget 截断；无权与不存在统一 `not_found` |

### ORCHESTRATE — `team_*`(规划,**cockpit-only :8932**)
| 意图 | 作用 |
|---|---|
| `team_surface` | 路由契约只读面 = 原生 `kanban_decompose` system_prompt + 项目 roster(`/team` 用 Opus 套它 dry-run,同源)(= routing_surface) |
| `team_commit` | 把拆好定稿的计划落成卡(大脑单写者,ADR 0009)(= plan_commit) |
| `team_roster` | 查团队三合一:默认/role/capability/division/tier 查 roster · `manifest=true` 整 team 投影 · `question=` 离线兜底候选角色(= roster_query + team_manifest + consult) |
| `workitem_create/get/list/update/accept/cancel` | ADR 0081 业务 WorkItem 面:create 幂等绑定 Hermes root Card;其余 Founder-only;Hand 不暴露 |

### cockpit_api 原语 / 家务(**cockpit-only :8932**,保留旧名 = founder 控制台手动兜底)
`kanban_complete` · `kanban_block` · `kanban_comment` · `kanban_cancel` ·
`kanban_unblock` · `kanban_reassign` · `kanban_subgraph` · `kanban_card` ·
`memory_write` · `memory_ingest_adr`。
> ⛔ **`kanban_claim` · `kanban_sweep` · `kanban_priority` 已退役**(2026-08-11,ADR 0112):
> 领卡改走 `work_lease` 拿租约、那趟 housekeeping sweep 的两件事在新执行面上都有更好的接班人、
> 卡级 priority 写了没人读。
> happy-path 这些**不由手碰**:complete/block 由手自己经 `work_signal` 落终态、
> 写记忆走 `learn_deposit`。底层 helper 始终在 `domains/execution/kanban_tools.py`、
> `domains/memory/memory_tools.py`(离线路径直调,不经 MCP)——移出手面只是不给它们 hand-MCP 包装。

> **run-id 守卫**:work_next 给 `run_id`;work_signal 携带它;bridge 原生 complete/check 全程带 `expected_run_id`,
> 晚到的过期完成被原子拒绝 → board 永远一致。守卫**逻辑在原生 `kanban_db`**,brain-mcp 只透传。
> **治理旧清单已整体移除**(2026-06-15):真闸 = 执行时人在 CC + CC 原生 permission;手无 push/钱/prod 凭证(结构性)。
> **记忆**:绝不自动改 curated `MEMORY.md`/`USER.md`;写入落 `global-notes.md`/项目文件(联邦记忆,引用不吞并)。

### Records 回执索引(**cockpit-only :8932**)
`record_append` · `record_list`。只保存 receipt id/type/time/actor/outcome 与语义引用,不保存回答、
卡片、result 或 memory 正文。权威落点与失败语义见
[`docs/briefs/cockpit-records-authority.md`](../docs/briefs/cockpit-records-authority.md)。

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
bash brain-mcp/run-selftests.sh           # ★ 一键全套门(自动 vendor 探测 + PYTHONPATH 引导 tests/ 下的 import _paths)
# 单跑(selftests 现集中在 brain-mcp/tests/;须 PYTHONPATH=brain-mcp 让 import _paths 解析):
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest.py             # kanban — 隔离临时库 pull→own→progress→finish + block + list/boards
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_runid.py       # run-id 守卫 — 过期完成被原子拒
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_worker_context.py  # work_context 复用原生 build_worker_context + 附件 fetch 远程取
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_housekeeping.py# housekeeping — reclaim + promote(薄包原生)
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_project.py     # project — 显式>roots(repo根)>error、worktree 归并(假 ctx)
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_memory.py      # memory — read/search/write + 真 ADR ingest + list
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_team.py        # team — roster + manifest + 执行器映射
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_persona.py     # persona — hand 失明门(ADR 0011)
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_multibrain.py  # 多脑 — create→executor-pull→complete(CC/Codex 各拉各的)
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_notebook.py    # notebook — search/read/越界防护(隔离临时库)
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_projector.py   # projector — roster→各执行器 subagent/注册物化
bash team/materialize/render/dispatch.sh cc   # projector:打印 CC 的 tool-hand 注册(物化)
```
- kanban selftest 用 `OC_HERMES_SRC=vendor/hermes-agent` 直接 import 真 `kanban_db`,跑全闭环,不碰真实看板。
- project/memory selftest 用临时目录/假 ctx —— 全离线、零花费。

## 路线

- ✅ 已落地:kanban · 项目 scope(0004)· memory(分层)· team 治理 + notebook · ADR 吸收 ·
  run-id 守卫 + bridge 占位 + 取消通道(0009/0010)· persona 失明门(0011)· owns 切卡(0012)· projector。
- **后续可选**:
  - **接第二个脑 Codex**:给若干 role 设 `hand: codex`,装 Codex(MCP 客户端连 brain-mcp + 跑
    `project.sh codex`),它经 `recall_board(view='mine', executor='codex')` 拉自己的活。机制已通,差真接 Codex。
  - **notebook 主动蒸馏 / Codex name→slug resolver / CC 自动写 ADR**。

每加一个域内能力,优先落在对应 `domains/<d>/`;跨域写动作进 `usecases/`;MCP 暴露只在 `server.py` 装配。
