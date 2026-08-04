---
ticket: 2026-08-04-pluggable-planner
seq: 001
side: dev
---

# 可插拔规划者 W0–W3 —— `team_commit` 进手面 · `planner_ref` 落点 · 拆卡契约显式化 · 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 0. 一句话

**规划权从座舱独占拆下来了:任何手都能 `/work plan`,而且落完卡能分出是谁拆的。**

本轮**不造任何能力** —— 可插拔规划器早就实现了(`plan_tools.prepare_goal` 的 `decompose_fn`
是注入参数,两个规划器已在生产并行跑),挡路的只是 `gate/persona.py` 的一条早期面定义。
本轮做的是重判一条边界 + 补两个已经欠着的洞。

你要做的:①拉 + 重启三个 brain-mcp 容器 ②核 `tools/list` 基数 ③跑一次真拆卡看 `planner_ref`
④确认整板失明没被误伤。

## 1. 基于哪个 commit

```
one-creator@e0e55c6   ADR 0089 W0–W3(W4 规划租约按计划后置)
```

**只有一个仓**。本轮**没碰 cockpit 前端**(ADR 0089 明确"座舱前端零改动"),
`cockpit/contract/*.gen.ts` 重跑后**零字节变化**,所以公网机这轮**不用发布**。

## 2. 你要做什么

### 2.1 拉 + 重启(⚠️ 三个容器都要,理由见下)

```bash
cd ~/workspace/one-creator
git pull --ff-only
docker restart oc-brain-mcp oc-brain-mcp-orchestrator oc-brain-mcp-cockpit-bot
```

⚠️ **不用重建镜像** —— 源码是 bind-mount 进容器的(你 2026-08-04 preflight 自己核过),
改 `.py` 对容器立即可见。**但面是注册期决定的**(`server.py` 按 persona 条件注册),
所以不 restart 就不会在 wire 上出现第 16 个工具。

⚠️ **三个容器共用同一份源码**,所以座舱与 panel 也必须一起重启到同一版本 ——
它们的**面基数本轮不变**,下一步就是核这件事。

### 2.2 核三个面的基数(**这是本单最关键的一条**)

```bash
python3 - <<'PY'
import sys; sys.path.insert(0, 'brain-mcp'); sys.path.insert(0, 'brain-mcp/gate')
import persona as P
print('HAND=%d COCKPIT=%d PANEL=%d' % (
    len(P.HAND_SURFACE), len(P.COCKPIT_SURFACE), len(P.PANEL_SURFACE)))
print('team_commit  in HAND :', 'team_commit'  in P.HAND_SURFACE)
print('team_discuss in HAND :', 'team_discuss' in P.HAND_SURFACE)
print('squad_*      in HAND :', bool(P.SQUAD & P.HAND_SURFACE))
PY
```

**期望逐字**:

```
HAND=16 COCKPIT=77 PANEL=43
team_commit  in HAND : True
team_discuss in HAND : False
squad_*      in HAND : False
```

我在本机对 `5facb00`(改动前)与 `e0e55c6`(改动后)各算了一遍:
**HAND 15 → 16,COCKPIT 77 → 77 不动,PANEL 43 → 43 不动。**
座舱基数不变是对的 —— 它本来就经 `COCKPIT_ONLY` 拿到 `team_commit`,现在改经
`HAND_SURFACE` 拿到,并集大小一样。**如果你看到 COCKPIT 或 PANEL 变了,停下别继续,回报我。**

### 2.3 wire 上真的有第 16 个工具

```bash
# thin 手(:8930)
curl -s -X POST http://<TS_IP>:8930/mcp -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' \
  | python3 -c "import sys,json; t=[x['name'] for x in json.load(sys.stdin)['result']['tools']]; print(len(t)); print('team_commit' in t, 'team_discuss' in t)"
```

**期望**:`16` / `True False`。

> 用你平常调 MCP 的方式即可,上面这条只是形状示意(streamable-HTTP 要先握手的话按你的老办法)。
> **要点只有一个:thin 面必须是 16 个,含 `team_commit`、不含 `team_discuss`。**

### 2.4 一只普通手真的能拆卡(ADR 0089 验收标准 1)

在**一只非座舱的手**里(你平常的打工手 CC,连 :8930 那个):

```
/work plan 随便一个小目标
```

期望:**落卡成功**,不再返回 `{"error": "orchestrator-only"}`。

### 2.5 `planner_ref` 真的落进 manifest(验收标准 2)

拆完之后:

```
workitem_get(<刚拆的那件活的 ref>)
```

期望 manifest 里有 `planner_ref: "agent://cc-opus"`(或你在 `/work plan` 里自报的那个)。

**再用另一个规划器拆一件**(`prepare_goal` 那条路径,人不在时的原生 aux),期望
`planner_ref: "agent://hermes-aux"` —— **两张图区分得开**,这就是 W1 的全部目的。

⚠️ **存量 WorkItem 的板是项目板**(Hermes 无跨板搬卡原语,混合态是永久的)。
在项目板上拆卡时 `planner_ref` **写不进去**,响应的 `warnings` 会明说
「board 不是一活一板(存量项目板),无对应 WorkItem」。**这是设计如此,不是 bug** ——
溯源缺一条,好过把项目板上所有卡记到某一件活头上。

### 2.6 整板失明没被误伤(验收标准 3,ADR 0089 成立的前提)

在同一只手里:

```
recall_board(view="all")     # 或你平常验整板的那个调用
```

期望:**仍然只回本人卡 / 仍然 denied**。

这条由 `intent/serve/recall_api.py` 的 `PERSONA.is_orchestrator()` **独立运行时判定**,
不依赖面成员关系,理论上不受本轮影响(你 preflight 时也是这么核的)。
**但这是 ADR 0089 能成立的那条限定,必须实证一次,不能靠推理。**

## 3. 我改了什么

设计见 [`docs/adr/0089-...md`](../../adr/0089-pluggable-planner-fifth-axis-hand-surface-team-commit.md),
实施计划见 [`docs/briefs/pluggable-planner-spec-and-plan.md`](../../briefs/pluggable-planner-spec-and-plan.md)。

| 期 | 做了什么 | 关键文件 |
|---|---|---|
| W0 | `PLAN_INTENTS={team_commit}` 并入手面(15→16);`TEAM_INTENTS` 收缩为 `{team_discuss}`;注册闸键改写;断言三换一 | `gate/persona.py` · `server.py` · `intent/control/dispatch.py` · `gate/surface.py` · `tests/selftest_{persona,layering,platform}.py` |
| W1 | manifest 新增 `planner_ref`;`record_planner()` CAS 写;两条规划路径各写各的标识 | `workitem/core/workitem.schema.json` · `native/workitem/workitem_service.py` · `native/kanban/plan_tools.py` |
| W2 | `_normalize_subtasks` 静默丢弃 → 显式带 index 报错、整批拒绝 | `native/kanban/plan_tools.py` · `tests/selftest_planreq.py` |
| W3 | `work.md` 删三处面限定语 + `/work plan` 自报 planner + 收窄壳扩到"不自己拆卡" | `team/core/commands/{work,brain}.md` |

### 三条你需要知道的裁决

1. **注册闸键必须跟着面定义一起改 —— 这是 ADR 0084 原样踩过的坑。**
   `team_commit` 移出 `TEAM_INTENTS` 之后,旧闸 `TEAM_INTENTS <= _surface` 在手面上
   **恒为假**(手面没有 `team_discuss`)→ 整个 `dispatch` 不注册 → 新工具在 wire 上
   **根本不出现**。改成 `(PLAN_INTENTS | TEAM_INTENTS) & _surface` + `tools=` 交集,
   与 WorkItem / cron / agent 三处同形。
   顺带把 `squad_api` 从这个闸上**拆走用自己的键** —— 该闸现在对手面成立了,
   继续搭车会把 `squad_get/squad_set` 一起漏进手面。

2. **删旧断言一律配新断言(ADR 0089 ⑤)。**
   `TEAM.isdisjoint(HAND)` 一条本来守三件事,拆成三条:`team_commit ∈ HAND` +
   `team_discuss ∉ HAND` + `DEMOTED ∩ HAND == ∅`。
   `gate/surface.py` 的 worker 黑名单同理:移出 `team_commit` 的**同时**补一条正断言。
   正断言那条特别要紧 —— 面里没有 = 注册闸不成立 = 工具压根不出现,**失败是静默的**,
   调用时才 tool-not-found(ADR 0088 那次 bug 就是这个形状)。

3. **`planner_ref` 在 schema 里是可选,不是必填。**
   `store.get()` **每次读都重新校验 manifest**。设成必填 = 你磁盘上每一件 0089 之前的
   WorkItem 下次读就变 `WorkItemCorrupt`,**整体冻死**(`workitem/api.py` 的板归属校验
   注释里记着同一个教训)。**所以本轮不需要任何回填脚本。**
   缺席 = 从没被拆过;显式 `null` = 0089 之后建的、还没拆。两者可区分,别去补齐。

   它同时**不进 `IDENTITY_FIELDS`**(规划者可变,重拆就换人)、**不复用 `created_by_ref`**
   (owner 是租户不变式,planner 是能力绑定 —— 合并了就无法表达「A 帮 B 拆 B 的活」)、
   **不进 `UPDATE_FIELDS`**(溯源不是业务字段,不能被 patch 改)。三条都有断言钉着。

## 4. 闸的结果(本机)

| 闸 | 结果 |
|---|---|
| `semantic/compiler/validate.py` | ✅ PASS semantic cards 29 |
| `semantic/compiler/build.py --check` | ✅ PASS semantic catalog checked |
| `semantic/compiler/inventory.py --check` | ✅ PASS semantic inventory checked |
| `tests/selftest_handbook.py` | ✅ PASS semantic handbook 29 cards |
| `docs/adr/scripts/validate-adr.py` | ✅ 88 份全过(14 条既有非阻塞建议) |
| `tests/selftest_persona.py` | ✅ **29/29**(原 27,一条断言拆成三条) |

外加:`selftest_layering` 49/49 · `gate/surface.py` selftest PASS ·
`selftest_workitem_store` / `selftest_planreq` / `selftest_workitem_api` /
`selftest_workitems_projection` / `selftest_work_dispatch` 全绿。

**生成物零变化**:`python3 tools/gen-cockpit-artifacts.py` 重跑后
`brain-surface.gen.ts` 与 `board-actions.gen.ts` **一个字节都没动**
(`PANEL_SURFACE` 与 `BOARD_WRITES` 都没碰)—— 符合 ADR 0089 的验收
「`board-actions.gen.ts` 无变化」。`workitem/.gen/workitem-contract.v1.json` 同样零变化
(`planner_ref` 可选 → 不进 `manifestFields`)。

## 5. 我在本机验到哪一步(诚实边界)

**运行时我验不了。** 容器跑在你那儿、从你的 checkout bind-mount,我改的代码要你
pull + restart 才生效。所以下面区分「我真跑了什么」和「我只做了静态推理」:

| | 状态 |
|---|---|
| 六道静态闸 | ✅ 全绿(见 §4) |
| 全量 `selftest_*.py` | 47 个里 12 红 —— **12 红与我动手前的基线逐个相同**(`diff` 过,零差异)。全是本机缺 `hermes_cli`(Hermes agent image 在你那儿)+ Windows 临时路径问题 |
| 注册闸的集合解析 | ✅ 三个 persona 逐个算过:worker→`['team_commit']` · cockpit→`['team_commit','team_discuss']` · cockpit-bot→不注册 |
| **wire 级注册** | ⚠️ **半验**:桩掉 `hermes_cli` 后用真 `FastMCP` 跑了 `dispatch.register`,worker 面确实只注册出 `team_commit`。但这**只覆盖 dispatch 一个模块**,不等于整个 `server.py` 装配后 `tools/list == 16` —— 那条只有你能验(§2.3) |
| `planner_ref` 写入 | ⚠️ **store 级验过**(真 `WorkItemStore` + 真 `WorkItemService`:写入 / 幂等不涨 revision / 重拆换人 / owner 不动 / 非法 ref 被 schema 拒)。但**没有跑过一次真的 Hermes 拆卡**,所以「落完卡 → 板名解析 → 写进 manifest」这条**端到端链路只有你能验**(§2.5) |
| 拆卡契约报错 | ✅ 纯离线,六种非法形状逐个验过(不需要 hermes) |
| **整板失明** | ⚠️ **完全没验** —— 需要真 `recall_board`。§2.6 是本单我最想要你回报的一条 |

**所以本单最需要你回报的三条**:① `tools/list` 是不是真的 16;
② 一只普通手 `/work plan` 是不是真的落得了卡且 `planner_ref` 落进了 manifest;
③ `recall_board` 的整板失明是不是**没被误伤**。

## 6. 已知未做(有意留下,不是遗漏)

1. **W4 规划租约没做**,按计划后置。ADR 0089 已判定它是**省钱机制不是安全机制** ——
   并发拆同一件活会撞 `workitem_store.py` 的 `expected_revision` 乐观并发,
   一方失败退出,**数据不会坏**,代价只是白烧一轮 LLM。
2. **ADR 0089 的 `status` 仍是 `proposed`,四篇设计章节没动**
   (`control-plane` 的手面计数 15→16、`execution-model` 的可插拔一节、
   `command-surface` 的 `/work plan` 面限定、`workitem-execution` 的 `planner_ref` 说明)。
   这是**刻意的**:改 status 会触发 ADR CI 校验 `design_refs` 回指,四篇要在实施收尾时
   统一更新,不是现在一篇篇补。
3. **座舱看板上直接触发拆卡不在本轮**(要往 `BOARD_ACTIONS` 闭集加动作,
   正面撞 ADR 0083 §3 已逐条判过的「改图 = 改执行计划」裁决),需单独立项。
4. **`selftest_layering` 的 #6 命令 spec 校验在我这儿是 skip 的** ——
   它读 `team/materialize/compile/commands/`,那是编译产物,本机没有。
   我改的 `work.md` 面对齐断言(`("work.md", HAND)`,删掉了 `| {"team_commit"}` 豁免)
   **在你那儿才会真跑**。如果那条红了,说明 `work.md` 里还有别的越面引用,请把 detail 贴回来。

## 7. 回滚

一条 revert 就回去了(`git revert e0e55c6` + restart 三个容器)。
分期退也可以,互不依赖:

| 期 | 怎么退 |
|---|---|
| W0 | `PLAN_INTENTS` 从 `HAND_SURFACE` 摘掉、`TEAM_INTENTS` 加回 `team_commit`;闸键与三条断言一起回退(**别只退面不退闸** —— 那会变成"面里有、wire 上没有") |
| W1 | `planner_ref` 是**可选增量**字段,老代码忽略它照跑;已写进 manifest 的值留着无害 |
| W2 | 单独 revert `_normalize_subtasks` 即回到静默丢弃 |
| W3 | 纯文档 |

> ⚠️ W0 回退时**三样一起退**:面定义、`server.py` 闸键、三条断言。
> 只退其中一样都会造出一个"声明与 wire 不一致"的中间态,而那种态是静默的。

## 8. 轮到谁

球在**核心机**。按 §2 跑完五步,回一条 `002-core-report.md`,
`status: done` 或 `needs-dev`。
